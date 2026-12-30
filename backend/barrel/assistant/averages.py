"""Price questions in the public edition, which has no spot prices.

Those prices belong to somebody else. The closest that this edition has are EIA's averages for the whole country, by month. So an
answer first says what is missing. Then it gives the average with EIA's forecast, and it names the page where EIA shows the spot
price. A gap between two places has no such answer: one average for the country cannot show it.
"""

from __future__ import annotations

import pandas as pd

from ..analytics import outlook_prices as O
from ..analytics import pricing as P
from ..core.taxonomy import DataClass
from ..store.edition import left_out
from ..store.repo import Repo
from . import links
from .answer import AssistantLineChart, AssistantWorking, CannotAnswer, Findings, Shown, Writer, listed, upper, when
from .endpoints import Page, read
from .phrases import is_nil
from .tools_markets import PUBLIC_QUESTIONS, PriceInputs, price_name

NO_SPOT = "This public edition has no spot prices"
_ONE_COUNTRY = "EIA's averages are for the whole country, so they cannot show a gap between two places."
_PARTS = {1: "one part", 2: "two parts", 3: "three parts"}


def refuse(why: str = "") -> CannotAnswer:
    """Nothing here can stand in for the price that somebody asked for."""
    return CannotAnswer(f"{left_out()} {why}".strip(), PUBLIC_QUESTIONS)


def of(price_id: str) -> str | None:
    """The average that stands in for a spot price. None if EIA has none, as for propane."""
    return "HEATING_OIL" if price_id.startswith("HEATING_OIL") else O.STANDS_FOR.get(P.PRICES[price_id].product)


def price(repo: Repo, q: PriceInputs) -> Findings:
    """The answer to a question about a price or a spread."""
    if q.look_for != "level":
        raise refuse("A monthly average cannot show how much a price moves from day to day.")
    ids = [q.id, q.other] if q.other else [q.id]
    if any(i in P.SPREADS for i in ids):
        if len(ids) > 1 or q.start:
            raise refuse()
        return _gap(repo, q)
    found = [of(i) for i in ids]
    if None in found:
        raise refuse(f"EIA has no average that could stand in for {price_name(ids[found.index(None)])}.")
    if len(ids) > 1 and found[0] == found[1]:
        raise refuse(_ONE_COUNTRY)
    return _over(repo, q) if q.start and q.end else _latest(repo, q, found)


def _read(repo: Repo, id: str, unit: str | None) -> Page:
    return read(repo, "prices", "/prices/average", id=id, unit=unit or O.AVERAGES[id].unit)


def _figure(page: Page, w: Writer, label: str, field: str, cls: DataClass = DataClass.DERIVED, period: str | None = None) -> Shown:
    """One figure of an average. EIA gives these prices in whole cents."""
    return page.figure(w, f"{page.data.name}, {label}", field, page.data.unit, cls, period=period or page.data.last.period, freq="M", digits=2)


def _latest(repo: Repo, q: PriceInputs, ids: list[str]) -> Findings:
    """The last month before EIA's forecast, how it compares with earlier years, and what EIA expects."""
    w, pages = Writer(repo), [_read(repo, i, q.unit) for i in ids]
    now, month = [_figure(p, w, "US average", "last") for p in pages], when(pages[0].data.last.period, "M")
    w.lead(f"{NO_SPOT}. The closest is EIA's US average for {O.AVERAGES[ids[0]].short}: {now[0]} in {month}." if len(ids) == 1 else
           f"{NO_SPOT}. The closest are EIA's US averages for {month}: {listed([f'{v} for {O.AVERAGES[i].short}' for i, v in zip(ids, now)])}.")
    for id, page in zip(ids, pages):
        x, short = page.data, O.AVERAGES[id].short
        if x.last.deviation is not None:
            gap = _figure(page, w, "against the same month of the five years before", "last.deviation")
            side = "in line with" if is_nil(gap) else f"{gap.size} {'above' if gap.value > 0 else 'below'}"
            word = "" if not q.judge or is_nil(gap) else "Yes. " if (gap.value > 0) == (q.judge == "high") else "No. "
            w.say(f"{word}{upper(short) if word else 'That' if len(ids) == 1 else upper(short)} is {side} the average of the same month in the five years before.")
        if x.ahead:
            w.say(f"For {when(x.ahead.period, 'M')}, EIA expects {_figure(page, w, 'EIA forecast', 'ahead', period=x.ahead.period)}{'' if len(ids) == 1 else f' for {short}'}.")
    if len(ids) == 1:
        w.say(pages[0].data.note, pages[0].source("note"))
    if q.reason:
        w.say("The data show how far this price moved. They do not say why it moved.")
    return _finish(w, pages)


def _over(repo: Repo, q: PriceInputs) -> Findings:
    """The average over a stretch of time in the past."""
    id = of(q.id)
    w, page = Writer(repo), _read(repo, id, q.unit)
    line, short = page.data.lines[0], O.AVERAGES[id].short
    first, last = pd.Timestamp(q.start), pd.Timestamp(q.end) + pd.offsets.MonthEnd(0)
    rows = [i for i, d in enumerate(line.dates) if first <= pd.Timestamp(d) <= last and line.values[i] is not None]
    if not rows:
        raise refuse(f"EIA's average for {short} has no month in that time.")
    at = lambda i, label: _figure(page, w, label, f"lines[0].values[{i}]", line.data_class, line.dates[i])
    if len(rows) == 1:
        w.lead(f"{NO_SPOT}. EIA's US average for {short} was {at(rows[0], 'US average')} in {when(line.dates[rows[0]], 'M')}.")
    else:
        mean = w.figure(f"{line.name}, average of the months", float(pd.Series([line.values[i] for i in rows], dtype=float).mean()), line.unit, DataClass.DERIVED, period=line.dates[rows[-1]], freq="M", digits=2,
                        source=page.source("lines[0].values"), working=AssistantWorking(rule="average", text="Average of the months in the period", of=[]))
        high, low = max(rows, key=lambda i: line.values[i]), min(rows, key=lambda i: line.values[i])
        w.lead(f"{NO_SPOT}. EIA's US average for {short} came to {mean} from {when(line.dates[rows[0]], 'M')} to {when(line.dates[rows[-1]], 'M')}.")
        w.say(f"The highest month was {when(line.dates[high], 'M')} with {at(high, 'highest month')}, and the lowest was {when(line.dates[low], 'M')} with {at(low, 'lowest month')}.")
    w.say(page.data.note, page.source("note"))
    return _finish(w, [page])


def _gap(repo: Repo, q: PriceInputs) -> Findings:
    """A crack or another gap between two products, by EIA's averages for the country."""
    d = P.SPREADS[q.id]
    sides = [[(of(id), abs(weight)) for id, weight in d.legs if (weight > 0) == positive] for positive in (True, False)]
    if {id for id, _ in sides[0]} == {id for id, _ in sides[1]}:
        raise refuse(_ONE_COUNTRY)
    unit, w = q.unit or d.unit, Writer(repo)
    pages = {id: _read(repo, id, unit) for id, _ in (*sides[0], *sides[1])}
    figures = {id: _figure(p, w, "US average", "last") for id, p in pages.items()}
    month = pages[sides[1][0][0]].data.last.period
    if any(p.data.last.period != month for p in pages.values()):
        raise refuse("EIA's averages for the two sides end in different months.")
    first = sides[0][0][0]
    if len(sides[0]) == 1:
        bought, text = figures[first], O.AVERAGES[first].short
    else:                                                   # a 3-2-1 crack buys two parts of gasoline and one of diesel
        parts = list(zip((id for id, _ in sides[0]), _ratio(sides[0])))
        mix = listed([f"{_PARTS[n]} {O.AVERAGES[id].short}" for id, n in parts])
        text = f"a mix of {mix}"
        bought = w.work(upper(text), "average", [figures[id] for id, n in parts for _ in range(n)], unit, f"Average of {mix}", period=month, freq="M")
    sold = sides[1][0][0]
    gap = w.work(f"{upper(text)}, less {O.AVERAGES[sold].short}", "difference", [bought, figures[sold]], unit, "The first average minus the second", period=month, freq="M")
    much = "the same as" if is_nil(gap) else f"{gap.size} {'more' if gap.value > 0 else 'less'} than"
    w.lead(f"{NO_SPOT}, so it cannot show {price_name(q.id)}. By EIA's US averages, {text} cost {much} {O.AVERAGES[sold].short} in {when(month, 'M')}.")
    w.say("It is made of " + listed([f"{O.AVERAGES[id].short} at {v}" for id, v in figures.items()]) + ".")
    if d.group in {"crack", "margin"}:
        w.limits.append("This is a gross margin. It leaves out every cost of refining.")
    return _finish(w, list(pages.values()))


def _ratio(legs: list[tuple[str, float]]) -> tuple[int, ...]:
    """The parts of a mix in whole numbers: (2, 1) for two thirds and one third."""
    for whole in range(2, 8):
        if all(abs(weight * whole - round(weight * whole)) < 1e-6 for _, weight in legs):
            return tuple(round(weight * whole) for _, weight in legs)
    raise ValueError("A mix needs parts in whole numbers.")


def _finish(w: Writer, pages: list[Page]) -> Findings:
    x, missing = pages[0].data, left_out()
    lines = [pages[0].data.lines[0], *(p.data.lines[0] for p in pages[1:])] if len(pages) > 1 else x.lines
    w.charts.append(AssistantLineChart(title=f"{x.name}, US average by month" if len(pages) == 1 else "EIA's US averages by month", unit=x.unit, lines=lines, source=pages[0].source("lines")))
    w.limits += [str(missing), x.limit]
    if missing.see:
        w.refer(missing.see.text, url=missing.see.url)                              # the page with the price that the question asked for
    w.refer(x.source, url=x.see.url)
    w.link("Prices", "prices", params={links.PRICE: x.id})
    w.suggestions += PUBLIC_QUESTIONS
    return w.done()
