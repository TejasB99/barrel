"""Tools about inventories: why they moved, which are furthest from normal, which moved most, and what usually follows."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Annotated, Literal

import pandas as pd
from pydantic import Field

from ..analytics import balances as B
from ..analytics import inventory as I
from ..analytics import seasonality as S
from ..analytics.lineage import balance_ref, series_ref
from ..core.taxonomy import CORE_PRODUCTS, PADDS, PRODUCTS, REGIONS, DataClass
from ..store.repo import Repo
from . import links
from .answer import (AssistantBarChart, AssistantBars, AssistantCell, AssistantColumn, AssistantRow, AssistantSource, AssistantTable, CannotAnswer, Findings, Shown, Writer, day, listed, market_text,
                     place_text, product_text, upper, when)
from .phrases import against_normal, is_nil, main_region, notice_of, rose
from .tool import Draft, FreqChoice, Inputs, ProductChoice, RegionChoice, Tool, not_yet_published
from .tools_lines import cell
from .tracks import Track, find, without_stocks

STOCK_REGIONS = ("US", "P1", "P1A", "P1B", "P1C", "P2", "P3", "P4", "P5")
CAUTION = "This is arithmetic. It shows which lines moved, not why they moved."
FOUR_WEEKS = 4


# ---------------------------------------------------------------------------
# Why stocks moved
# ---------------------------------------------------------------------------
class ExplainInputs(Inputs):
    product: ProductChoice
    region: RegionChoice
    at: date | None = None
    freq: FreqChoice | None = None
    asked: Literal["down", "up", "low", "high"] | None = None       # what the question takes for granted
    one_week: bool = False                                          # "why did stocks draw last week" is about that week, not about four


def fill_explain(d: Draft) -> None:
    d.product(tuple(PRODUCTS), what="This explanation")
    d.region(tuple(REGIONS), what="This explanation")
    d.at("W")
    d.freq()
    p = d.r.period
    if p.kind in {"day", "week"} if p else d.r.has("last_week", "this_week", "previous_week"):
        d.put("one_week", True)
    said = d.r.standing if d.r.standing and d.r.direction is None else d.r.direction
    if said:
        d.put("asked", said)


@dataclass
class Driver:
    """One line of the balance against its normal rate, and what that does to stocks."""

    label: str
    now: Shown
    normal: Shown
    effect: Shown                   # kb/d on stocks. Above zero builds them


def explain(repo: Repo, q: ExplainInputs) -> Findings:
    w, t = Writer(repo), find(repo, q.product, q.region, "stocks", q.freq)
    at, late = t.on(q.at), not_yet_published(repo, t.freq, q.at)
    where, week = main_region(q.region), q.one_week and t.freq == "W"
    drivers, span = _drivers(w, repo, q.product, where, t.freq, at, 1 if week else FOUR_WEEKS)
    moved = t.figure(w, "change_4" if t.freq == "W" and not week else "change", at)
    over = f"over the four weeks to {day(at)}" if t.freq == "W" and not week else f"in {when(at, t.freq)}"
    normal = against_normal(w, t, at)
    # The lines of a whole region cannot explain a part of it.
    past = q.at is not None and at < t.last                             # an earlier period is told in the past tense
    steps = 1 if week or t.freq == "M" else FOUR_WEEKS
    said = _why(t, moved, over, normal, _because(t, at, drivers, moved, steps) if where == q.region else "", q.asked, past, week)
    w.lead((f"{late} " if late else "") + said)
    level, more = t.figure(w, "value", at), [x for x in (normal if normal and normal not in said else "", _year(w, t, at, past)) if x]        # nothing is said twice
    w.say(f"They {'stood' if past else 'stand'} at {level}{', ' if more else ''}{' and '.join(more)}.")
    if week and t.has("change_4", at):
        w.say(f"Over four weeks they {rose(t.figure(w, 'change_4', at))}.")
    elif t.freq == "W":
        _pace(w, repo, q, at)
    if drivers:
        w.say(_line_by_line(drivers, span, "" if where == q.region else f"for {place_text(where)} as a whole, "))
        w.table = _driver_table(drivers, span)
        w.charts.append(AssistantBarChart(title=f"Effect on stocks against normal, {span}", unit="kb/d", categories=[d.label for d in drivers], horizontal=True, diverging=True,
                                          series=[AssistantBars(id="effect", name="Effect on stocks", values=[d.effect.value for d in drivers])]))
    if drivers and (note := _closing_note(q.product, where, t.freq)):
        w.limits.append(note)
    if where == q.region and _leaves_a_gap(t, at, drivers, moved, steps):
        w.limits.append("These lines do not add up exactly to the change against normal, because some of them have fewer than five years behind their average.")
    if t.freq == "W" and where != "US":
        _latest_month(w, repo, q.product, where, at, "" if where == q.region else f" for {place_text(where)} as a whole")
    if where != q.region:
        w.limits.append(f"EIA publishes stocks but no balance for {place_text(q.region)}. The other lines are for {place_text(where)}.")
    notice_of(w, t)
    w.limits.append(CAUTION)
    if week:
        w.limits.append("Weekly figures come from a sample survey, so one week can be noisy.")
    w.charts.append(t.seasonal_chart(w, at))
    if where == q.region and B.supported(q.product, where, t.freq):
        w.link("Supply and demand", "balance", product=q.product, region=where, freq=t.freq, at=q.at and at)
    w.link("Inventories", "inventories", product=q.product, region=q.region, at=q.at and at)
    w.suggestions += [f"What usually happens to {market_text(q.product, q.region)} stocks at this time of year?", f"When has {market_text(q.product, where)} looked like this before?"]
    return w.done()


def _why(t: Track, moved: Shown, over: str, normal: str | None, because: str, asked: str | None, past: bool = False, week: bool = False) -> str:
    """The direct answer. It checks what the question takes for granted before explaining it."""
    name, gap = upper(t.name), t.stats(t.on(moved.figure.period)).get("deviation" if t.key else "vs_avg")
    actual = 0 if is_nil(moved) else 1 if moved.value > 0 else -1
    went = f"{name} {rose(moved)} {over}"
    if asked in {"low", "high"}:
        true = gap is not None and (gap < 0) == (asked == "low")
        are = "were" if past else "are"
        if not true:
            return f"{name} {are} not {asked} for the time of year: they {are} {normal or 'without enough history to judge'}."
        return f"{name} {are} {asked}: {normal}. They {rose(moved)} {over}{because}."
    want = {"down": -1, "up": 1}.get(asked or "")
    if want and actual != want:
        still = f" They {'were' if past else 'are'} still {normal}." if normal and gap is not None and (gap < 0) == (want < 0) and "in line" not in normal else ""
        return f"{name} did not {'fall' if want < 0 else 'rise'} {over}: they {rose(moved)}.{still}" if past or week else f"{name} are not {'falling' if want < 0 else 'rising'} now: they {rose(moved)} {over}.{still}"
    return f"{went}{because}."


def _usual_move(t: Track, at: pd.Timestamp, steps: int) -> tuple[float | None, int]:
    """What stocks usually do over the same weeks or in the same month, in MMbbl, and the days in that time."""
    before = t.values.index[max(0, t.values.index.get_loc(at) - steps)]
    then, now = t.stats(before).get("avg"), t.stats(at).get("avg")
    return None if then is None or now is None else now - then, (at - before).days


def _leaves_a_gap(t: Track, at: pd.Timestamp, drivers: list[Driver], moved: Shown, steps: int) -> bool:
    """Whether the lines explain another change than the one of the stocks. A line that EIA began or split within the five years has a shorter average than the others."""
    usual, days = _usual_move(t, at, steps)
    if not drivers or usual is None or moved.value is None or not days:
        return False
    effects = [d.effect.value for d in drivers]
    return abs(sum(effects) - 1000 * (moved.value - usual) / days) > max(3.0, 0.05 * max(map(abs, effects)))


def _because(t: Track, at: pd.Timestamp, drivers: list[Driver], moved: Shown, steps: int) -> str:
    """What stands out in a move. The season explains a part of most moves, so the line that pushed hardest gets the credit only for the rest."""
    normal, _ = _usual_move(t, at, steps)
    if not drivers or is_nil(moved) or normal is None:
        return ""
    direction, word, other = (1, "rise", "fall") if moved.value > 0 else (-1, "fall", "rise")
    usual = direction * normal                                          # below zero, they usually go the other way
    beyond = abs(moved.value) - usual                                   # how much further they went than that
    if usual > 0 and abs(beyond) < 0.1 * usual:
        return f", about the usual {word} for the season"
    if beyond <= 0:
        return f", a smaller {word} than is normal for the season"
    top = max(drivers, key=lambda d: d.effect.value * direction)
    why = f", mainly because {top.label.lower()} ran {top.effect.size} {'above' if top.now.value > top.normal.value else 'below'} normal" if top.effect.value * direction > 0 else ""
    return (f", a larger {word} than is normal for the season" if usual > 0 else f", at a time of year when they usually {other}" if usual < -0.1 * beyond else "") + why


def _year(w: Writer, t: Track, at: pd.Timestamp, past: bool = False) -> str:
    if not t.has("yoy", at):
        return ""
    yoy, before = t.figure(w, "yoy", at), "a year earlier" if past else "a year ago"
    return f"the same as {before}" if is_nil(yoy) else f"{yoy.size} {'higher' if yoy.value > 0 else 'lower'} than {before}"


def _pace(w: Writer, repo: Repo, q: ExplainInputs, at: pd.Timestamp) -> None:
    """The four-week pace beside the usual pace for the same weeks."""
    key = B.inventory_key(q.product, q.region, "W")
    r = I.reading(repo.get(key, end=at))
    if r.pace is None or r.normal_pace is None:
        return
    path = links.api(repo, "/inventory/reading", product=q.product, region=q.region, at=at)
    pace = w.figure("Average daily change over four weeks", r.pace, "kb/d", DataClass.DERIVED, period=at, freq="W", source=AssistantSource(path=path, field="pace_kbd"))
    usual = w.figure("Usual daily change over the same four weeks", r.normal_pace, "kb/d", DataClass.DERIVED, period=at, freq="W", source=AssistantSource(path=path, field="normal_pace_kbd"))
    w.say(f"That is {'no change' if is_nil(pace) else ('a build' if pace.value > 0 else 'a draw') + f' of {pace.size}'} on average. The usual pace for these weeks is "
          f"{'no change' if is_nil(usual) else ('a build' if usual.value > 0 else 'a draw') + f' of {usual.size}'}.")


def _drivers(w: Writer, repo: Repo, product: str, region: str, freq: str, at: pd.Timestamp, weeks: int = FOUR_WEEKS) -> tuple[list[Driver], str]:
    """Each line against its five-year average: a mean of four weeks or one week of weekly data, the month itself for monthly data."""
    if not B.supported(product, region, freq) or without_stocks(repo, product, region, freq):
        return [], ""
    b = B.get_balance(repo, product, region, freq)
    index = b.values.index[b.values.index <= at]
    periods = index[-weeks:] if freq == "W" else index[-1:]
    if len(periods) < (weeks if freq == "W" else 1):
        return [], ""
    stats = {p: B.summarise(b, p) for p in periods}
    span = f"four weeks to {day(periods[-1])}" if freq == "W" and weeks > 1 else when(periods[-1], freq)
    out = []
    for row in b.rows:
        if not row.sign:
            continue
        now = [stats[p][row.id]["current"] for p in periods]
        normal = [stats[p][row.id]["avg"] for p in periods]
        if None in now or None in normal or max(map(abs, now + normal)) < 0.05:
            continue
        label = _label(product, freq, row)
        args = dict(period=periods[-1], freq=freq)
        a = w.average(f"{market_text(product, region)}, {label.lower()}", [balance_ref(b, row.id, p) for p in periods], now, "kb/d", f"Average, {span}", **args)
        c = w.average(f"{market_text(product, region)}, normal {label.lower()}", [balance_ref(b, row.id, p, "avg") for p in periods], normal, "kb/d", f"Five-year average for the same period, {span}", **args)
        effect = w.work(f"Effect of {label.lower()} on stocks", "difference", [a, c] if row.sign > 0 else [c, a], "kb/d",
                        "This period minus normal" if row.sign > 0 else "Normal minus this period, because this line takes oil out of stock", **args)
        out.append(Driver(label, a, c, effect))
    if product == "CRUDE" and (region == "US" or region == "P3" and freq == "M"):
        out += _reserve(w, repo, freq, periods, span)
    return sorted(out, key=lambda d: -abs(d.effect.value)), span


def _reserve(w: Writer, repo: Repo, freq: str, periods: pd.DatetimeIndex, span: str) -> list[Driver]:
    """Barrels that leave the Strategic Petroleum Reserve. The balance holds all crude, and the answer is about commercial stocks, so a release adds to them.

    Without this line the others would explain another change than the one in the answer.
    """
    try:
        t = find(repo, "CRUDE", "US", "spr", freq)
    except CannotAnswer:
        return []
    index = t.values.index
    if periods[0] not in index or periods[-1] not in index or not index.get_loc(periods[0]):
        return []
    first, last = index[index.get_loc(periods[0]) - 1], periods[-1]
    if not (t.has("avg", first) and t.has("avg", last)):
        return []
    days, args = (last - first).days, dict(period=last, freq=freq)
    rate = w.given(f"kb/d in one MMbbl over {days} days", 1000 / days, "kb/d", f"1,000 divided by {days} days", DataClass.DERIVED)
    name, out = "Releases from the strategic reserve", []
    for what, label in (("value", name), ("avg", f"Normal {name.lower()}")):
        barrels = w.work(f"{label}, {span}", "difference", [t.figure(w, what, first), t.figure(w, what, last)], "MMbbl", "The reserve before, minus the reserve after", **args)
        out.append(w.work(f"US crude, {label[0].lower()}{label[1:]}", "product", [barrels, rate], "kb/d", f"The barrels released, spread over {days} days", **args))
    effect = w.work(f"Effect of {name.lower()} on stocks", "difference", out, "kb/d", "This period minus normal", **args)
    return [Driver(name, *out, effect)]


_LABELS = {"product_supplied": "Demand", "refinery_production": "Production", "net_receipts": "Net receipts", "implied_adjustment": "Balancing adjustment", "biofuel_production": "Biofuel production",
           "field_production": "Field production", "adjustments": "Supply adjustment", "commercial_imports": "Imports"}
#: Labels that take a plural verb.
_SEVERAL = {"Imports", "Exports", "Net receipts", "Refinery runs", "Releases from the strategic reserve", "Transfers to crude oil supply"}
#: By week, EIA adjusts finished gasoline only. The part for blending components is in the balancing line.
_IN_PART = {("GASOLINE", "W", "adjustments"): "Supply adjustment of finished gasoline"}


def _label(product: str, freq: str, row: B.Row) -> str:
    """A line of the balance in a sentence. The line that closes a regional balance takes oil out of a region for a fuel, and brings it in for crude and for blending components."""
    if row.id == "implied_outflow":
        return "Net outflow" if row.sign < 0 else "Receipts and field production" if product == "CRUDE" else "Net receipts and adjustment"
    if row.id == "refinery_inputs":
        return "Refinery runs" if product == "CRUDE" else "Use by refiners and blenders"
    return _IN_PART.get((product, freq, row.id)) or _LABELS.get(row.id, row.label)


def _closing_note(product: str, region: str, freq: str) -> str | None:
    """What the line is that EIA does not publish, and that BARREL works out so that the balance closes."""
    row = B.closing_row(product, region, freq)
    if row is None or row.id != "implied_outflow":
        return None
    if row.sign < 0:
        missing = "demand or exports for this product" if region == "US" else "demand, exports or receipts for one region"
        return f"EIA does not publish weekly {missing}. \"Net outflow\" is what they must add up to: demand plus exports{'' if region == 'US' else ' minus receipts'}."
    if product == "CRUDE":
        return ("EIA does not publish weekly field production, exports or movements for one region. \"Receipts and field production\" is what they must add up to, less exports."
                + (" It also holds what the Strategic Petroleum Reserve releases, because the reserve is on the Gulf Coast." if region == "P3" else ""))
    return "EIA does not publish weekly movements or adjustments for this product in one region. \"Net receipts and adjustment\" is what they must add up to."


def _line_by_line(drivers: list[Driver], span: str, whole: str) -> str:
    """Each line in one sentence. ``whole`` names the region when the question was about a part of it."""
    bits = []
    for d in drivers[:4]:
        effect = "no effect" if is_nil(d.effect) else f"{'adds' if d.effect.value > 0 else 'takes'} {d.effect.size} {'to' if d.effect.value > 0 else 'from'} stocks"
        bits.append(f"{d.label.lower()} {d.now} against a normal {d.normal} ({effect})")
    return f"{upper(whole + 'line by line')}, {span}: {'; '.join(bits)}."


def _driver_table(drivers: list[Driver], span: str) -> AssistantTable:
    columns = [AssistantColumn(id="line", label="Line", kind="text"), AssistantColumn(id="now", label="Now", unit="kb/d"), AssistantColumn(id="normal", label="Five-year average", unit="kb/d"),
               AssistantColumn(id="effect", label="Effect on stocks", unit="kb/d", kind="change")]
    return AssistantTable(title=f"What moved stocks against normal, {span}", columns=columns, note="Above zero builds stocks. Below zero draws them.",
                          rows=[AssistantRow(id=d.now.figure.id, cells=[AssistantCell(text=d.label), cell(d.now), cell(d.normal), cell(d.effect)]) for d in drivers])


def _latest_month(w: Writer, repo: Repo, product: str, region: str, at: pd.Timestamp, whole: str) -> None:
    """The latest month with every line, because weekly data cannot split a region's outflow."""
    if not B.supported(product, region, "M") or without_stocks(repo, product, region, "M"):
        return
    index = B.get_balance(repo, product, region, "M").values.index
    index = index[index <= at]
    if not len(index):
        return
    drivers, _ = _drivers(w, repo, product, region, "M", index[-1])
    bits = [f"{d.label.lower()} {'were' if d.label in _SEVERAL else 'was'} {d.effect.size} {'above' if d.now.value > d.normal.value else 'below'} average "
            f"({'builds' if d.effect.value > 0 else 'draws'} stocks)" for d in drivers[:3] if not is_nil(d.effect)]
    if bits:
        w.say(f"{when(index[-1], 'M')} is the latest month with every line{whole}. In it, {'; '.join(bits)}.")


# ---------------------------------------------------------------------------
# Furthest from normal
# ---------------------------------------------------------------------------
class DeviationInputs(Inputs):
    products: Annotated[tuple[ProductChoice, ...], Field(min_length=1, max_length=8)] = tuple(CORE_PRODUCTS)
    regions: Annotated[tuple[RegionChoice, ...], Field(min_length=1, max_length=9)] = PADDS
    side: Literal["both", "low", "high"] = "both"
    count: Annotated[int, Field(ge=1, le=20)] = 10
    ask: Literal["largest", "count"] = "largest"
    at: date | None = None


def fill_deviations(d: Draft) -> None:
    r = d.r
    if r.has("how_many"):
        d.put("ask", "count")
    if r.products:
        d.put("products", tuple(p for p in r.products if p != "TOTAL")[:8] or tuple(CORE_PRODUCTS))
    elif chosen := d.chosen("product", tuple(PRODUCTS)):
        d.put("products", (chosen,), "choice")
    if r.regions and not r.has("all_regions"):
        d.put("regions", tuple(r.regions) if len(r.regions) > 1 or r.regions[0] != "US" else STOCK_REGIONS)
    elif "products" in d.values and len(d.values["products"]) == 1:
        d.put("regions", STOCK_REGIONS[1:], "default")
    if r.standing in {"low", "high"}:
        d.put("side", r.standing)
    if r.count:
        d.put("count", min(20, r.count))
    d.at("W")
    if not r.products:
        d.ask("product", "Only one product?", [(p, upper(product_text(p))) for p in CORE_PRODUCTS], required=False)


def deviations(repo: Repo, q: DeviationInputs) -> Findings:
    w = Writer(repo)
    late = not_yet_published(repo, "W", q.at)
    found: list[tuple[Track, pd.Timestamp, dict]] = []
    for p in q.products:
        for r in q.regions:
            try:
                t = find(repo, p, r, "stocks", "W")
            except CannotAnswer:
                continue
            if t.freq != "W":
                continue
            at = t.on(q.at)
            stats = S.snapshot(t.values, "W", at)
            if stats.get("deviation_pct") is not None:
                t._stats[at] = stats
                found.append((t, at, stats))
    if not found:
        raise CannotAnswer("EIA does not publish weekly stocks for that choice.", ["Show me the largest seasonal inventory deviations."])
    side = {"low": lambda x: x < 0, "high": lambda x: x > 0, "both": lambda x: True}[q.side]
    ranked = sorted((f for f in found if side(f[2]["deviation_pct"])), key=lambda f: -abs(f[2]["deviation_pct"]))
    if not ranked:
        w.lead(f"No market in this list is {'below' if q.side == 'low' else 'above'} its five-year average in {when(found[0][1], 'W')}.")
        return w.done()
    t, at, _ = ranked[0]
    pct, stocks, gap = t.figure(w, "deviation_pct", at), t.figure(w, "value", at), t.figure(w, "deviation", at)
    largest = f"The largest {'gap' if q.side == 'both' else 'shortfall' if q.side == 'low' else 'surplus'} is in {t.name}: {stocks} in {when(at, 'W')}, {pct.size} {'above' if pct.value > 0 else 'below'} the five-year average."
    everything = [x.figure(w, "deviation_pct", a) for x, a, _ in found]
    share = _how_many(w, q.side, everything, at) if len(found) > 3 or q.ask == "count" else ""
    w.lead((f"{late} " if late else "") + (share if q.ask == "count" else largest))
    if q.ask == "count":
        w.say(largest)
    others = [f"{x.name} ({x.figure(w, 'deviation_pct', a).signed})" for x, a, _ in ranked[1:4]]
    if others:
        w.say(f"Next come {listed(others)}.")
    big, big_at, _ = max(ranked, key=lambda f: abs(f[2]["deviation"]))
    if big is not t:
        barrels = big.figure(w, "deviation", big_at)
        w.say(f"In barrels, the largest gap is {big.name}, {barrels.size} {'above' if barrels.value > 0 else 'below'} average.")
    if share and q.ask != "count":
        w.say(share)
    w.table = _deviation_table(w, ranked[:q.count])
    shown = ranked[:q.count]
    w.charts.append(AssistantBarChart(title=f"Stocks against the five-year average, {when(at, 'W')}", unit="%", categories=[upper(x.name.removesuffix(" stocks")) for x, _, _ in shown], horizontal=True,
                                      diverging=True, series=[AssistantBars(id="deviation", name="Against average", values=[s["deviation_pct"] for _, _, s in shown])]))
    w.charts.append(t.seasonal_chart(w, at))
    w.limits.append("Percentages compare markets of different sizes. A small market can show a large percentage on few barrels.")
    if any(x.product == "CRUDE" for x, _, _ in shown):
        w.limits.append("Crude means commercial stocks. The Strategic Petroleum Reserve is left out.")
    w.link("Inventories", "inventories", product=t.product, region=t.region, at=q.at and at)
    w.suggestions += [f"Why are {t.name} so {'low' if pct.value < 0 else 'high'}?", "Which markets are tightest?"]
    return w.done()


def _how_many(w: Writer, side: str, gaps: list[Shown], at: pd.Timestamp) -> str:
    """"Stocks are below the five-year average in 7 of 20 markets ..."."""
    word = "above" if side == "high" else "below"
    hits = [x for x in gaps if (x.value > 0) == (word == "above") and x.value]
    return (f"Stocks are {word} the five-year average in {w.count(f'Markets {word} average', hits, '', f'Markets with stocks {word} the five-year average')} of "
            f"{w.count('Markets compared', gaps, '', 'Markets in this comparison')} markets in {when(at, 'W')}.")


def _deviation_table(w: Writer, rows: list[tuple[Track, pd.Timestamp, dict]]) -> AssistantTable:
    columns = [AssistantColumn(id="market", label="Market", kind="text"), AssistantColumn(id="stocks", label="Stocks", unit="MMbbl"), AssistantColumn(id="avg", label="Five-year average", unit="MMbbl"),
               AssistantColumn(id="deviation", label="Gap", unit="MMbbl", kind="change"), AssistantColumn(id="deviation_pct", label="Gap", unit="%", kind="change"),
               AssistantColumn(id="percentile", label="Percentile", unit="percentile")]
    out = []
    for t, at, _ in rows:
        cells = [AssistantCell(text=upper(t.name.removesuffix(" stocks"))), *[cell(t.figure(w, c, at)) for c in ("value", "avg", "deviation", "deviation_pct", "percentile")]]
        out.append(AssistantRow(id=t.key or t.name, cells=cells, source=AssistantSource(path=links.api(w.repo, "/seasonal", key=t.key, at=at)),
                                to=links.screen("inventories", as_of=w.repo.as_of, product=t.product, region=t.region)))
    return AssistantTable(title="Largest gaps to the five-year average", columns=columns, rows=out, note="Percentile: share of the last five years, for this time of year, with lower stocks.")


# ---------------------------------------------------------------------------
# What moved most this week
# ---------------------------------------------------------------------------
class ChangeInputs(Inputs):
    products: Annotated[tuple[ProductChoice, ...], Field(min_length=1, max_length=8)] = tuple(CORE_PRODUCTS)
    regions: Annotated[tuple[RegionChoice, ...], Field(min_length=1, max_length=9)] = PADDS
    side: Literal["both", "down", "up"] = "both"
    count: Annotated[int, Field(ge=1, le=20)] = 10
    at: date | None = None


def fill_changes(d: Draft) -> None:
    r = d.r
    if r.products:
        d.put("products", tuple(p for p in r.products if p != "TOTAL")[:8] or tuple(CORE_PRODUCTS))
    elif chosen := d.chosen("product", tuple(PRODUCTS)):
        d.put("products", (chosen,), "choice")
    if r.regions and not r.has("all_regions"):
        d.put("regions", tuple(r.regions) if r.regions != ["US"] else ("US",))
    if r.direction:
        d.put("side", r.direction)
    if r.count:
        d.put("count", min(20, r.count))
    d.at("W")
    if not r.products:
        d.ask("product", "Only one product?", [(p, upper(product_text(p))) for p in CORE_PRODUCTS], required=False)


def changes(repo: Repo, q: ChangeInputs) -> Findings:
    w = Writer(repo)
    late = not_yet_published(repo, "W", q.at)
    found: list[tuple[Track, pd.Timestamp, float, float]] = []
    for p in q.products:
        for r in q.regions:
            try:
                t = find(repo, p, r, "stocks", "W")
            except CannotAnswer:
                continue
            at = t.on(q.at)
            if t.freq == "W" and t.has("change", at):
                change, before = t.stats(at)["change"], t.stats(at)["previous"]
                if q.side == "both" or (change < 0) == (q.side == "down"):
                    found.append((t, at, change, 100 * change / before if before else 0.0))
    if not found:
        raise CannotAnswer("No market in this list moved that way in the latest week.", ["Which markets experienced the largest changes this week?"])
    by_size, by_share = max(found, key=lambda f: abs(f[2])), max(found, key=lambda f: abs(f[3]))
    big, at = by_size[0], by_size[1]
    barrels = big.figure(w, "change", at)
    lead = f"{late} " if late else ""
    if q.side != "both":
        w.lead(f"{lead}The largest {'fall' if q.side == 'down' else 'rise'} was in {big.name}: {barrels.size} in {when(at, 'W')}, to {big.figure(w, 'value', at)}.")
    elif by_share[0] is big:
        w.lead(f"{lead}{upper(big.name)} moved most: they {rose(barrels)} in {when(at, 'W')}.")
    else:
        share = _share(w, by_share[0], by_share[1])
        w.lead(f"{lead}In {when(at, 'W')}, {big.name} moved most in barrels ({barrels.signed}), and {by_share[0].name} moved most for their size ({share.signed}).")
    order = sorted(found, key=lambda f: -abs(f[2]))
    if q.regions == PADDS or len(q.regions) > 1:
        national = []
        for p in q.products:
            t = find(repo, p, "US", "stocks", "W")
            if t.freq == "W" and t.has("change", t.on(q.at)):
                national.append(f"{product_text(p)} {rose(t.figure(w, 'change', t.on(q.at)))}")
        if national:
            w.say(f"For the country as a whole, {listed(national)}.")
    unusual = [(t, a, _rank(repo, t, a)) for t, a, _, _ in order[:q.count]]
    odd = max((x for x in unusual if x[2] is not None), key=lambda x: abs(x[2] - 50), default=None)
    if odd and abs(odd[2] - 50) >= 45:
        rank = _rank_figure(w, repo, *odd)
        w.say(f"The most unusual for the time of year is {odd[0].name}: the change ranks at the {rank} percentile of all earlier years.")
    if q.side == "both":
        _price_moves(w, repo, at if q.at else None)
    w.table = _change_table(w, repo, [(t, a) for t, a, _, _ in order[:q.count]])
    shown = order[:q.count]
    w.charts.append(AssistantBarChart(title=f"Change in stocks, {when(at, 'W')}", unit="MMbbl", categories=[upper(t.name.removesuffix(" stocks")) for t, *_ in shown], horizontal=True, diverging=True,
                                      series=[AssistantBars(id="change", name="Change on the week", values=[c for _, _, c, _ in shown])]))
    w.charts.append(big.seasonal_chart(w, at))
    w.limits.append("Weekly figures come from a sample survey, so one week can be noisy.")
    w.link("Inventories", "inventories", product=big.product, region=big.region, at=q.at and at)
    w.link("Alerts", "signals")
    w.suggestions += [f"Why are {big.name} changing?", "What looks unusual right now?"]
    return w.done()


def _share(w: Writer, t: Track, at: pd.Timestamp) -> Shown:
    now = t.figure(w, "value", at)
    index = t.values.index
    before = index[index.get_loc(at) - 1]
    return w.work(f"{t.name}, change on the week", "percent_change", [now, t.figure(w, "value", before)], "%", "This week against the week before")


def _rank(repo: Repo, t: Track, at: pd.Timestamp) -> float | None:
    return I._change_rank(I.weekly_changes(t.values[t.values.index <= at]).change)[0]


def _rank_figure(w: Writer, repo: Repo, t: Track, at: pd.Timestamp, rank: float | None) -> Shown:
    source = AssistantSource(path=links.api(repo, "/inventory/reading", product=t.product, region=t.region, at=at), field="change_percentile")
    return w.figure(f"{t.name}, rank of the weekly change", rank, "percentile", DataClass.DERIVED, period=at, freq="W", source=source)


def _change_table(w: Writer, repo: Repo, rows: list[tuple[Track, pd.Timestamp]]) -> AssistantTable:
    columns = [AssistantColumn(id="market", label="Market", kind="text"), AssistantColumn(id="value", label="Stocks", unit="MMbbl"), AssistantColumn(id="change", label="Change on the week", unit="MMbbl", kind="change"),
               AssistantColumn(id="change_4", label="Over four weeks", unit="MMbbl", kind="change"), AssistantColumn(id="deviation_pct", label="Against average", unit="%", kind="change")]
    out = []
    for t, at in rows:
        cells = [AssistantCell(text=upper(t.name.removesuffix(" stocks"))), *[cell(t.figure(w, c, at)) for c in ("value", "change", "change_4", "deviation_pct")]]
        out.append(AssistantRow(id=t.key or t.name, cells=cells, source=AssistantSource(path=links.api(repo, "/seasonal", key=t.key, at=at)),
                                to=links.screen("inventories", as_of=repo.as_of, product=t.product, region=t.region)))
    return AssistantTable(title="Largest changes in stocks", columns=columns, rows=out)


def _price_moves(w: Writer, repo: Repo, at: pd.Timestamp | None = None) -> None:
    """The spot price that moved most over the last five trading days, when the price module is there. ``at`` is the last day of an earlier week."""
    try:
        from ..analytics import pricing as P
    except ImportError:
        return
    best = None
    for id_, p in P.PRICES.items():
        s = P.daily(repo, id_, p.unit)
        s = s if at is None else s[s.index <= at]
        if len(s) > 6 and s.iloc[-6] > 0:
            move = float(s.iloc[-1] / s.iloc[-6] - 1)
            if best is None or abs(move) > abs(best[1]):
                best = (id_, move, s)
    if best is None:
        return
    id_, _, s = best
    p = P.PRICES[id_]
    now = w.figure(p.name, s.iloc[-1], p.unit, DataClass.REPORTED, period=s.index[-1], freq="D", ref=series_ref(p.key, s.index[-1]))
    then = w.figure(p.name, s.iloc[-6], p.unit, DataClass.REPORTED, period=s.index[-6], freq="D", ref=series_ref(p.key, s.index[-6]))
    move = w.work(f"{p.name}, change over five trading days", "percent_change", [now, then], "%", "Latest price against the price five trading days before", freq="D")
    w.say(f"Among spot prices, {p.name.split(',')[0]} ({p.place}) moved most over five trading days: it {rose(move)} to {now} on {day(s.index[-1])}.")


# ---------------------------------------------------------------------------
# What usually happens
# ---------------------------------------------------------------------------
class PatternInputs(Inputs):
    product: ProductChoice
    region: RegionChoice
    at: date | None = None


def fill_pattern(d: Draft) -> None:
    d.product(tuple(PRODUCTS), what="This comparison")
    d.region(tuple(REGIONS), what="This comparison")
    d.at("W")


YEARS = 15


def pattern(repo: Repo, q: PatternInputs) -> Findings:
    w, t = Writer(repo), find(repo, q.product, q.region, "stocks", "W")
    if t.freq != "W":
        raise CannotAnswer(f"EIA does not publish weekly {market_text(q.product, q.region)} stocks, so BARREL cannot compare weeks.")
    at, s = t.on(q.at), t.values
    table = I.same_week(s, at, YEARS)
    earlier = table.iloc[1:]
    known = earlier.dropna(subset=["after_4"])
    if len(known) < 3:
        raise CannotAnswer("There are too few earlier years to describe what usually happens.")
    path = links.api(repo, "/inventory/same-week", product=q.product, region=q.region, at=at, history=YEARS)

    def fig(label: str, value: float | None, unit: str, field: str) -> Shown:
        return w.figure(label, value, unit, DataClass.DERIVED, period=at, freq="W", source=AssistantSource(path=path, field=field))

    average, builds, years = fig("Average change over the next four weeks", earlier.after_4.mean(), "MMbbl", "average_after_4"), int((known.after_4 > 0).sum()), len(known)
    up = 2 * builds >= years
    if up:
        count = fig("Years with a build", builds, "", "builds_after_4")
    else:
        count = w.work("Years with a draw", "difference", [fig("Years compared", years, "", "years_after_4"), fig("Years with a build", builds, "", "builds_after_4")], "", "Years compared minus years with a build")
    w.lead(f"{upper(t.name)} usually {'rise' if up else 'fall'} over the four weeks after this one: they {'rose' if up else 'fell'} in {count} of the last {fig('Years compared', years, '', 'years_after_4')} years.")
    w.say(f"The average change over those four weeks was {average.signed}. Over eight weeks it was {fig('Average change over the next eight weeks', earlier.after_8.mean(), 'MMbbl', 'average_after_8').signed}.")
    now = t.figure(w, "value", at)
    normal = against_normal(w, t, at)
    w.say(f"Stocks are {now} in {when(at, 'W')}{f', {normal}' if normal else ''}.")
    columns = [AssistantColumn(id="date", label="Week ending", kind="date"), AssistantColumn(id="level", label="Stocks", unit="MMbbl"), AssistantColumn(id="deviation_pct", label="Against average", unit="%", kind="change"),
               AssistantColumn(id="change", label="That week", unit="MMbbl", kind="change"), AssistantColumn(id="after_4", label="Next four weeks", unit="MMbbl", kind="change"),
               AssistantColumn(id="after_8", label="Next eight weeks", unit="MMbbl", kind="change")]
    rows = []
    for x in table.to_dict("records"):
        cells = [AssistantCell(text=f"{x['date']:%Y-%m-%d}"), AssistantCell(value=x["level"], data_class=DataClass.REPORTED, ref=series_ref(t.key, x["date"]))]
        cells += [AssistantCell(value=x[c], data_class=None if x[c] is None else DataClass.DERIVED, field=f"rows[year={x['year']}].{c}") for c in ("deviation_pct", "change", "after_4", "after_8")]
        rows.append(AssistantRow(id=str(x["year"]), cells=cells))
    w.table = AssistantTable(title="The same week in earlier years, and what followed", columns=columns, rows=rows, source=AssistantSource(path=path))
    w.charts.append(t.seasonal_chart(w, at))
    w.limits.append("This is what happened before. It is not a forecast.")
    w.link("Inventories", "inventories", product=q.product, region=q.region, at=q.at and at)
    w.suggestions += [f"When has {market_text(q.product, main_region(q.region))} looked like this before?"]
    return w.done()


TOOLS = (
    Tool("explain_stocks", "Explain a change in stocks", "Which lines of supply and use moved stocks away from normal.", "balance", ExplainInputs, fill_explain, explain,
         examples=("Why are East Coast distillate inventories declining?",)),
    Tool("deviations", "Rank stocks against normal", "Markets whose stocks are furthest from the five-year average for the week.", "query", DeviationInputs, fill_deviations, deviations,
         examples=("Show me the largest seasonal inventory deviations.",)),
    Tool("changes", "Rank the week's changes", "Markets whose stocks moved most in the latest week, and the price that moved most.", "query", ChangeInputs, fill_changes, changes,
         examples=("Which markets experienced the largest changes this week?",)),
    Tool("usual_pattern", "Show the usual pattern", "The same week in earlier years, and what stocks did next.", "history", PatternInputs, fill_pattern, pattern,
         examples=("What usually happens to East Coast distillate stocks at this time of year?",)),
)
