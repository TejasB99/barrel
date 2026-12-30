"""Tools that read lines of data: one figure, a history, a comparison, a whole balance."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Annotated, Literal

import numpy as np
import pandas as pd
from pydantic import Field

from ..analytics import balances as B
from ..analytics.lineage import balance_ref, series_ref
from ..api.schemas import Line, line_from
from ..core.calendar import season_week
from ..core.taxonomy import CORE_PRODUCTS, HUBS, PADDS, PRODUCTS, REFINING_DISTRICTS, REGIONS, SUBPADDS
from ..store.repo import Repo
from . import links
from .answer import (AssistantBarChart, AssistantBars, AssistantCell, AssistantColumn, AssistantLineChart, AssistantRow, AssistantSource, AssistantStep, AssistantTable, AssistantWaterfallChart,
                     CannotAnswer, Findings, Shown, Writer, day, listed, market_text, place_text, product_text, region_text, upper, when)
from .phrases import SCREEN_OF, against_normal, in_period, is_nil, main_region, notice_of, questions_about, rose, say_moves, say_range, say_year, they
from .reader import back_to
from .tool import Draft, FreqChoice, Inputs, ProductChoice, RegionChoice, Tool, not_yet_published
from .tracks import MEASURES, OF_REFINERIES, Track, find, no_balance, without_stocks

MeasureChoice = Literal[tuple(MEASURES)]                                        # type: ignore[valid-type]
AnyRegion = Literal[(*REGIONS, *HUBS, *REFINING_DISTRICTS)]                     # type: ignore[valid-type]
BUTTON_MEASURES = ("stocks", "production", "demand", "imports", "exports", "net_receipts")
#: Measures with a natural product when the question names none.
USUAL_PRODUCT = {"retail": "GASOLINE"}


def measure_words(measure: str) -> str:
    return upper(MEASURES[measure].noun)


def _measure(d: Draft, default: str | None = None) -> str | None:
    """The first measure in the question. A build or a draw is about stocks."""
    said = next((m for m in d.r.measures if m in MEASURES), None)
    if chosen := d.chosen("measure", tuple(MEASURES)):
        d.put("measure", chosen, "choice")
    elif said:
        d.put("measure", said)
    elif d.context.previous.get("measure") in MEASURES:
        d.put("measure", d.context.previous["measure"], "previous")
    elif default:
        d.put("measure", default, "default")
    else:
        d.ask("measure", "Which figure?", [(m, measure_words(m)) for m in BUTTON_MEASURES])
    return d.values.get("measure")


def _where(d: Draft, measure: str | None) -> None:
    """Product and region for a line. Refinery measures need no product."""
    if d.r.hubs == ["CUSHING"] and measure in {None, "stocks"} and not d.chosen("region", tuple(REGIONS)):
        d.put("region", "CUSHING")
        d.put("product", "CRUDE")
        return
    if measure in OF_REFINERIES:
        d.put("product", "CRUDE", "question")
    else:
        d.product(tuple(PRODUCTS), default=USUAL_PRODUCT.get(measure or ""), what="BARREL")
    if measure == "spr":
        d.put("region", "US")
    else:
        d.region(tuple(REGIONS), default="US" if measure in OF_REFINERIES or measure in USUAL_PRODUCT else None, what="BARREL")


# ---------------------------------------------------------------------------
# One figure
# ---------------------------------------------------------------------------
class LevelInputs(Inputs):
    product: ProductChoice
    region: AnyRegion
    measure: MeasureChoice
    at: date | None = None
    freq: FreqChoice | None = None
    asked: Literal["year", "year_up", "year_down", "low", "high", "down", "up", "change"] | None = None     # what the question wants to know first
    reason: bool = False            # the question asked why, and this line has no breakdown
    four_weeks: bool = False        # "over the last month", where EIA has the weeks and not yet the month
    over: date | None = None        # the first day of a month that EIA has published by week only: a rate is then the average of those weeks


def fill_level(d: Draft) -> None:
    r = d.r
    _where(d, _measure(d, default="stocks"))
    d.at("W" if _by_week(d) else "M")
    d.freq()
    if (r.has("last_month") or r.has("now") and r.has("monthly")) and not r.period and _has_weeks(d):
        d.values.pop("freq", None)
        d.origins.pop("freq", None)
        d.put("four_weeks", True)
        d.assume(f"EIA's monthly figures end in {d.repo.latest_period('M'):%B %Y}, so this uses the weekly ones and looks at four weeks.")
    _weeks_of_a_month(d)
    if r.asks_if and r.standing:
        d.put("asked", r.standing)
    elif r.has("year_ago"):                                             # "do we import more gasoline than last year" is not about last week
        d.put("asked", {"up": "year_up", "down": "year_down"}.get(r.direction if r.asks_if else "", "year"))
    elif r.direction or r.has("change"):
        d.put("asked", r.direction or "change")
    if r.has("why"):
        d.put("reason", True)


def _by_week(d: Draft) -> bool:
    """Whether EIA publishes the line of this question every week. It decides what "a month ago" means."""
    v = d.values
    return bool(d.r.ago and v.get("product") and v.get("region") and v.get("measure") and _is_weekly(d.repo, v["product"], v["region"], v["measure"]))


def _weeks_of_a_month(d: Draft) -> None:
    """EIA publishes a month about two months after it ends. For a month in between, its last weekly report says more than the month before."""
    p, month, week, v = d.r.period, d.repo.latest_period("M").date(), d.repo.latest_period("W").date(), d.values
    if p is None or p.kind != "month" or not month < p.end or p.start > week or not (v.get("product") and v.get("region") and v.get("measure")):
        return
    try:
        if find(d.repo, v["product"], v["region"], v["measure"], "W").freq != "W":
            return
    except CannotAnswer:
        return
    d.put("freq", "W")
    d.put("at", min(p.end, week))
    level = MEASURES[v["measure"]].level
    if not level:
        d.put("over", p.start)
    elif v["measure"] == "stocks" and (d.r.direction or d.r.has("change")):
        d.put("four_weeks", True)
    d.assume(f"EIA's monthly figures end in {month:%B %Y}, so this uses {'the last weekly report' if level else 'the weekly reports'} of {p.start:%B %Y}.")


def _has_weeks(d: Draft) -> bool:
    """Whether EIA counts these stocks every week."""
    v = d.values
    if v.get("measure", "stocks") != "stocks" or not (v.get("product") and v.get("region")) or v.get("at"):
        return False
    try:
        return find(d.repo, v["product"], v["region"], "stocks", "W").freq == "W"
    except CannotAnswer:
        return False


def level(repo: Repo, q: LevelInputs) -> Findings:
    w, t = Writer(repo), find(repo, q.product, q.region, q.measure, q.freq)
    late = not_yet_published(repo, t.freq, q.at)
    at = t.on(q.at)
    value, normal = t.figure(w, "value", at), against_normal(w, t, at)
    month = q.four_weeks and q.asked in {None, "down", "up", "change"} and t.freq == "W" and bool(t.key) and t.has("change_4", at)
    change = _change_first(w, t, at, value, q.asked or "change", month) if (month or q.asked in {"down", "up", "change"}) and t.has("change", at) else None
    year = _year_first(w, t, at, value, q.asked) if q.asked in {"year", "year_up", "year_down"} and t.has("yoy", at) else None
    weeks = t.values[(t.values.index >= pd.Timestamp(q.over)) & (t.values.index <= at)] if q.over and t.freq == "W" else []
    if len(weeks) > 1 and not year:
        mean, first = _mean(w, t, weeks, f"average of the weekly reports of {q.over:%B %Y}"), pd.Timestamp(q.over)
        before = t.values[(t.values.index >= first - pd.DateOffset(months=1)) & (t.values.index < first)]
        if change and len(before) > 1:                                  # "did demand rise in November"
            old = _mean(w, t, before, f"average of the weekly reports of {before.index[-1]:%B %Y}")
            gap = w.work(f"{t.name}, change of the monthly average", "difference", [mean, old], t.unit, "The later average minus the earlier one", period=at, freq="W")
            up = gap.value > 0
            moved = "did not change" if is_nil(gap) else f"did not {'rise' if q.asked == 'up' else 'fall'}" if q.asked in {"up", "down"} and (q.asked == "up") != up else "rose" if up else "fell"
            w.lead(f"{upper(t.name)} {moved} in {q.over:%B %Y}: the weekly reports of that month averaged {mean}, against {old} in the month before.")
        else:
            w.lead(f"{upper(t.name)} averaged {mean} in the weekly reports of {q.over:%B %Y}.")
        _year_before(w, t, weeks, mean, f"The average for {q.over:%B}" if change else "That")
        w.say(f"The last of them had {value}{f', {normal}' if normal else ''}, for {when(at, t.freq)}.")
        return _close_level(w, repo, t, at, q)
    text = change or year or (_yes_or_no(t, at, value, normal, q.asked) if q.asked in {"low", "high"} and normal else None) or f"{upper(t.name)} {t.was} {value} {in_period(t, at)}{f', {normal}' if normal else ''}."
    w.lead(f"{late} {text}" if late else text)
    if change:
        if month:
            w.say(f"{they(t)} {rose(t.figure(w, 'change', at))} in the last of these weeks.")
        elif t.freq == "W" and t.key and t.has("change_4", at):
            w.say(f"{they(t)} {rose(t.figure(w, 'change_4', at))} over four weeks.")
        if normal:
            w.say(f"{they(t)} {t.was} {normal}.")
        say_year(w, t, at)
    elif year:
        _four_weeks(w, t, at, t.on(at - timedelta(days=364)))
        if normal:
            w.say(f"{they(t)} {t.was} {normal}.")
        if t.has("change", at):
            w.say(f"{they(t)} {rose(t.figure(w, 'change', at))} in the {'week' if t.freq == 'W' else 'month'}.")
    else:
        say_moves(w, t, at)
    say_range(w, t, at)
    if q.reason:
        w.say("The data show how far this line moved. They do not say why it moved.")
    return _close_level(w, repo, t, at, q)


def _close_level(w: Writer, repo: Repo, t: Track, at: pd.Timestamp, q: LevelInputs) -> Findings:
    """What stands under every answer about one figure: notes, the chart, the screen and the next questions."""
    notice_of(w, t)
    w.charts.append(t.seasonal_chart(w, at))
    screen = SCREEN_OF.get(t.measure, "balance")
    w.link(links.SCREENS[screen], screen,
           product=t.product, region=t.region if t.region in REGIONS else "P2", freq=t.freq, at=q.at and at, params=_line(t, screen))
    if t.region in REGIONS and t.product in CORE_PRODUCTS:
        w.suggestions += questions_about(t.product, main_region(t.region))
    return w.done()


def _line(t: Track, screen: str) -> dict[str, str] | None:
    """Opens the screen on this line."""
    if screen == "inventories" and t.measure == "days_supply":
        return {links.MEASURE: "days"}
    return {links.LINE: t.row} if screen == "balance" and t.row and t.row != "stocks_end" else None


def _change_first(w: Writer, t: Track, at: pd.Timestamp, value: Shown, asked: str, month: bool = False) -> str:
    """"US crude stocks rose 0.83 MMbbl in the week ending ..., to 423.3 MMbbl"."""
    change, it, over = t.figure(w, "change_4" if month else "change", at), they(t).lower(), f"over the four weeks to {day(at)}" if month else in_period(t, at)
    if is_nil(change):
        return f"{upper(t.name)} did not change {over}: {it} stayed at {value}."
    moved = f"{rose(change)} {over}, to {value}"
    if asked == "change" or (change.value > 0) == (asked == "up"):
        return f"{upper(t.name)} {moved}."
    return f"{upper(t.name)} did not {'rise' if asked == 'up' else 'fall'}: {it} {moved}."


def _year_first(w: Writer, t: Track, at: pd.Timestamp, value: Shown, asked: str) -> str:
    """"No: at 245 kb/d in the week ending ..., US gasoline imports were 423 kb/d lower than a year earlier"."""
    gap = t.figure(w, "yoy", at)
    side = "the same as" if is_nil(gap) else f"{gap.size} {'higher' if gap.value > 0 else 'lower'} than"
    if asked == "year":
        then = t.on(at - timedelta(days=364)) if t.values.index[0] <= at - timedelta(days=364) else None
        old = t.figure(w, "value", then) if then is not None else None
        same = old is not None and old.value is not None and value.value is not None and abs(value.value - old.value - gap.value) < 1e-6          # EIA's weeks can shift by one over the years
        return f"{upper(t.name)} {t.was} {value} {in_period(t, at)}, {side} a year earlier{f', when {they(t).lower()} {t.was} {old}' if same and not is_nil(gap) else ''}."
    return f"{'Yes' if not is_nil(gap) and (gap.value > 0) == (asked == 'year_up') else 'No'}: at {value} {in_period(t, at)}, {t.name} {t.was} {side} a year earlier."


def _four_weeks(w: Writer, t: Track, at: pd.Timestamp, then: pd.Timestamp) -> None:
    """One week of a rate jumps, so four weeks say more."""
    now, old = t.values[t.values.index <= at].iloc[-4:], t.values[t.values.index <= then].iloc[-4:]
    if t.freq == "W" and not MEASURES[t.measure].level and len(old) == 4:
        x, y = _mean(w, t, now, "average of four weeks"), _mean(w, t, old, "average of the same four weeks then")
        w.say(f"Over {'the last' if at == t.last else 'those'} four weeks {they(t).lower()} averaged {x}, against {y} in the same weeks of {then:%Y}.")


def _yes_or_no(t: Track, at: pd.Timestamp, value: Shown, normal: str, asked: str) -> str:
    """Low and high mean below and above the five-year average for the time of year. The size of the gap stands beside the word."""
    stats = t.stats(at)
    gap, average = stats.get("deviation" if t.key else "vs_avg"), stats.get("avg")
    small = abs(gap) < 1 if t.unit == "%" else bool(average) and abs(gap / average) < 0.02
    word = "No" if "in line" in normal or (gap < 0) != (asked == "low") else "Slightly" if small else "Yes"
    return f"{word}: at {value} {in_period(t, at)}, {t.name} {t.was} {normal}."


# ---------------------------------------------------------------------------
# A history
# ---------------------------------------------------------------------------
class HistoryInputs(Inputs):
    product: ProductChoice
    region: AnyRegion
    measure: MeasureChoice
    start: date | None = None
    end: date | None = None
    freq: FreqChoice | None = None
    look_for: Literal["trend", "last_low", "last_high", "record_low", "record_high", "lowest", "highest", "last_below", "last_above", "largest_fall", "largest_rise", "largest_move", "last_fall", "last_rise"] = "trend"         # lowest and highest: of the time asked for. Falls and rises: from one report to the next
    threshold: Annotated[float, Field(ge=-100_000, le=100_000)] | None = None  # for the last time below or above a level, in the unit of the line
    average: bool = False           # a rate over a named year or quarter is an average
    yes_no: bool = False            # "are exports at a record?"
    against: date | None = None     # sets two times side by side: this is the first day of the earlier one
    against_to: date | None = None


def fill_history(d: Draft) -> None:
    _where(d, _measure(d, default="stocks"))
    p, latest = d.r.period, d.repo.latest_period("W").date()
    if d.r.has("compare") and d.r.periods:
        times = sorted(d.r.periods, key=lambda x: x.start)
        if len(times) == 1 and p.kind != "year":                    # "now against December 2022": from the end of that month to now
            d.put("start", p.end - timedelta(days=6))
            return
        d.put("against", times[0].start)                            # "2025 against 2024", "now against 2019"
        d.put("against_to", times[0].end)
        if len(times) > 1:
            d.put("start", times[-1].start)
            d.put("end", times[-1].end)
            if {x.kind for x in times} <= {"month", "quarter", "year"}:
                d.put("freq", "M")
        return
    if d.r.since:
        d.put("start", d.start(latest))
        if p:
            d.put("end", p.end)
    elif p:
        d.put("start", p.start)
        d.put("end", p.end)
    elif d.r.back:
        d.put("start", back_to(d.r.back, latest))
    low = d.r.extreme == "low" if d.r.extreme else d.r.standing == "low" or (d.r.standing is None and d.r.direction != "up")
    if d.r.has("weekly") and (d.r.direction or d.r.has("change")) and (d.r.has("rank") or d.r.has("last_time") and any(s.unit == "MMbbl" for s in d.r.sizes)):          # "the biggest weekly draw", "when did stocks last draw 5 million barrels in a week"
        side, size = {"down": "fall", "up": "rise"}.get(d.r.direction or "", "move"), next((s.value for s in d.r.sizes if s.unit == "MMbbl"), None)
        d.put("look_for", f"last_{side}" if d.r.has("last_time") and size and side != "move" else f"largest_{side}")
        d.put("freq", "W")
        if size and d.values["look_for"].startswith("last"):
            d.put("threshold", size)
        return
    if d.r.extreme and (d.r.since or p or d.r.back):
        d.put("look_for", "lowest" if low else "highest")
    elif d.r.has("ever") or d.r.extreme:
        d.put("look_for", "record_low" if low else "record_high")
        if d.r.asks_if:
            d.put("yes_no", True)
    elif d.r.has("last_time"):
        level = next((s.value for s in d.r.sizes if s.unit in {"MMbbl", "kb/d", "%"}), None)
        if level is not None and not (d.missing or d.r.standing or d.r.direction or d.r.extreme):          # "when did stocks last have 30 MMbbl": from where they are now, up or down to that level
            low = find(d.repo, d.values["product"], d.values["region"], d.values["measure"]).values.iloc[-1] > level
        d.put("look_for", ("last_low" if low else "last_high") if level is None else "last_below" if low else "last_above")      # "when did stocks last fall below 110 million barrels"
        if level is not None:
            d.put("threshold", level)
    rate = not MEASURES[d.values.get("measure", "stocks")].level
    if d.r.since and not p and rate and (latest - d.values["start"]).days <= 380 and "look_for" not in d.values:         # "demand this year"
        d.put("average", True)
    if p and not d.r.since:
        if p.kind in {"month", "quarter"} or p.kind == "year" and rate:         # months are EIA's final figures. Weeks are estimates
            d.put("freq", "M")
        if p.kind in {"quarter", "year"} and rate and len(d.r.periods) == 1 and "look_for" not in d.values:
            d.put("average", True)
    if d.r.has("monthly") and "freq" not in d.values:               # "which month had the highest demand"
        d.put("freq", "M")


def history(repo: Repo, q: HistoryInputs) -> Findings:
    w, t = Writer(repo), find(repo, q.product, q.region, q.measure, q.freq)
    end = t.on(q.end)
    if q.against:
        return _two_times(w, t, end, q)
    start = pd.Timestamp(q.start) if q.start else end - pd.DateOffset(years=5)
    s = t.values[(t.values.index >= start) & (t.values.index <= end)]
    if len(s) < 2:
        raise CannotAnswer(f"EIA has fewer than two figures for {t.name} between {start:%B %Y} and {end:%B %Y}.")
    if q.look_for == "trend":
        _trend(w, t, s, q.average)
    elif q.look_for.startswith("largest") or q.look_for in {"last_fall", "last_rise"} and q.threshold is not None:
        s = _weekly_moves(w, t, end, q)
    elif q.look_for in {"last_below", "last_above"} and q.threshold is not None:
        _last_past(w, t, end, q.threshold, below=q.look_for == "last_below")
        s = t.values[t.values.index <= end].iloc[-(52 if t.freq == "W" else 12) * 15:]
    elif q.look_for in {"lowest", "highest"}:
        _extreme(w, t, s, low=q.look_for == "lowest")
    elif q.look_for.startswith("record"):
        _record(w, t, end, low=q.look_for == "record_low", asked=q.yes_no)
        s = t.values[t.values.index <= end]
    else:
        _last_time(w, t, end, low=q.look_for == "last_low")
        s = t.values[t.values.index <= end].iloc[-(52 if t.freq == "W" else 12) * 15:]
    notice_of(w, t)
    w.charts.append(t.line_chart(w, s))
    screen = SCREEN_OF.get(t.measure, "balance")
    w.link(links.SCREENS[screen], screen, product=t.product, region=t.region if t.region in REGIONS else "P2", freq=t.freq, at=q.end and end, params=_line(t, screen))
    w.suggestions += _ask_next(t)
    return w.done()


def _weekly_moves(w: Writer, t: Track, end: pd.Timestamp, q: HistoryInputs) -> pd.Series:
    """The largest changes from one report to the next, or the last one of a given size. A missing week makes no change."""
    if t.freq != "W":
        raise CannotAnswer(f"EIA publishes {t.name} by month only, so there is no weekly change.", ["What was the largest weekly draw in US distillate stocks?"])
    known = t.values[t.values.index <= end]
    change = known.diff()[known.index.to_series().diff().dt.days == 7].dropna()
    if q.start:
        change = change[change.index >= pd.Timestamp(q.start)]
    if change.empty:
        raise CannotAnswer(f"EIA has no two weeks in a row for {t.name} in that time.", ["What was the largest weekly draw in US distillate stocks?"])
    side = q.look_for.split("_")[1]
    since, begins = f" since {day(q.start)}" if q.start else " on record", "" if q.start else f"EIA's weekly record starts in {known.index[0]:%Y}."
    word, words = {"fall": ("draw", "draws"), "rise": ("build", "builds"), "move": ("change", "changes")}[side]
    ranked = (change[change < 0].sort_values() if side == "fall" else change[change > 0].sort_values(ascending=False) if side == "rise" else change.reindex(change.abs().sort_values(ascending=False).index)).index
    if not len(ranked):
        raise CannotAnswer(f"{upper(t.name)} did not {side} in any week{since}.", [f"What are {t.name}?"])
    size = lambda at: t.figure(w, "change", at)
    if q.look_for.startswith("last"):
        limit = w.given("Size in the question", q.threshold or 0.0, t.unit, "The size in your question")
        hits = change[change <= -q.threshold] if side == "fall" else change[change >= q.threshold]
        if hits.empty:
            w.lead(f"{upper(t.name)} have {f'not {side[:4]}en by {limit.typed} in one week{since}' if side == 'fall' and q.start else f'not risen by {limit.typed} in one week{since}' if q.start else f'never fallen by {limit.typed} in one week' if side == 'fall' else f'never risen by {limit.typed} in one week'}.")
        else:
            at = hits.index[-1]
            w.lead(f"{upper(t.name)} last {'fell' if side == 'fall' else 'rose'} by {limit.typed} or more in {when(at, 'W')}: they {rose(size(at))}, to {t.figure(w, 'value', at)}.")
            if len(hits) <= 20:
                count = w.count("Weeks with a change of that size", [size(x) for x in hits.index], "", "Weeks with a change of that size or more")
                w.say(f"That has happened in {count} {'week' if len(hits) == 1 else 'weeks'}{since}.")
        w.say(f"The largest weekly {word}{since} was {size(ranked[0]).size}, in {when(ranked[0], 'W')}.")
    else:
        w.lead(f"The largest weekly {word} in {t.name}{since} was {size(ranked[0]).signed if side == 'move' else size(ranked[0]).size}, to {t.figure(w, 'value', ranked[0])} in {when(ranked[0], 'W')}.")
        if len(ranked) > 1:
            w.say(f"Next {'come' if len(ranked) > 2 else 'comes'} " + listed([f"{size(x).signed} in {when(x, 'W')}" for x in ranked[1:3]]) + ".")
    if begins:
        w.say(begins)
    if ranked[0] != known.index[-1] and known.index[-1] in change.index:
        w.say(f"In the latest report, for {when(known.index[-1], 'W')}, they {rose(size(known.index[-1]))}.")
    shown = list(ranked[:10])
    w.table = AssistantTable(title=f"Largest weekly {words} in {t.name}{since if q.start else ''}", columns=[
        AssistantColumn(id="week", label="Week ending", kind="date"), AssistantColumn(id="change", label="Change on the week", unit=t.unit, kind="change"), AssistantColumn(id="value", label="Stocks after it", unit=t.unit),
        AssistantColumn(id="deviation_pct", label="Against average", unit="%", kind="change")],
        rows=[AssistantRow(id=f"{x:%Y-%m-%d}", source=AssistantSource(path=links.api(w.repo, "/seasonal", key=t.key, at=x)), to=links.screen("inventories", as_of=w.repo.as_of, product=t.product, region=t.region, freq="W", at=x) if t.region in REGIONS else None,
                           cells=[AssistantCell(text=f"{x:%Y-%m-%d}"), cell(size(x)), cell(t.figure(w, "value", x)), cell(t.figure(w, "deviation_pct", x)) if t.has("deviation_pct", x) else AssistantCell()]) for x in shown])
    w.limits.append("Weekly figures come from a sample survey, and holidays move deliveries from one week to the next. A single week can be noisy.")
    return known[known.index >= (pd.Timestamp(q.start) if q.start else max(known.index[0], min(shown[0], end - pd.DateOffset(years=5))))]


def _trend(w: Writer, t: Track, s: pd.Series, average: bool) -> None:
    last, first, high, low = s.index[-1], s.index[0], s.idxmax(), s.idxmin()
    now, then = t.figure(w, "value", last), t.figure(w, "value", first)
    change = w.work(f"{t.name}, change since {when(first, t.freq)}", "difference", [now, then], "points" if t.unit == "%" else t.unit, "Latest figure minus the first one", period=last)
    if average:
        mean = _mean(w, t, s, "average")
        w.lead(f"{upper(t.name)} averaged {mean} from {when(first, t.freq)} to {when(last, t.freq)}.")
        _year_before(w, t, s, mean)
    ends = f"{they(t) if average else upper(t.name)} {t.was} {now} {in_period(t, last)}, {'the same as' if is_nil(change) else f'{change.size} ' + ('higher than' if change.value > 0 else 'lower than')} {in_period(t, first)}."
    (w.say if average else w.lead)(ends)
    top, bottom = t.figure(w, "value", high), t.figure(w, "value", low)
    w.say(f"The highest figure over that time was {top} {in_period(t, high)}. The lowest was {bottom} {in_period(t, low)}.")
    if normal := against_normal(w, t, last):
        w.say(f"The {'latest figure is' if last == t.last else 'last of these figures was'} {normal}.")


def _mean(w: Writer, t: Track, s: pd.Series, label: str) -> Shown:
    refs = [series_ref(t.key, i) if t.key else balance_ref(t.balance, t.row, i) for i in s.index]
    return w.average(f"{t.name}, {label}", refs, list(s), t.unit, f"Average of {len(s)} {'months' if t.freq == 'M' else 'weeks'}", period=s.index[-1], freq=t.freq)


def _year_before(w: Writer, t: Track, s: pd.Series, mean: Shown, subject: str = "That") -> None:
    """The average of the same weeks or months a year earlier, for a stretch of a year at most."""
    steps = 52 if t.freq == "W" else 12
    places = t.values.index.get_indexer(s.index) - steps
    if len(s) > steps or places.min() < 0:
        return
    apart = (s.index - t.values.index[places]).days
    if apart.min() < 358 or apart.max() > 372:                                                              # a gap in the record would pair other weeks
        return
    before = _mean(w, t, t.values.iloc[places], "average a year earlier")
    change = w.work(f"{t.name}, this average against the one a year earlier", "percent_change", [mean, before], "%", "The later average against the earlier one", period=s.index[-1])
    w.say(f"{subject} is {'in line with' if is_nil(change) else f'{change.size} ' + ('more' if change.value > 0 else 'less') + ' than'} the average of the same {'weeks' if t.freq == 'W' else 'months'} a year earlier, {before}.")


def _two_times(w: Writer, t: Track, end: pd.Timestamp, q: HistoryInputs) -> Findings:
    """Two years, quarters or months side by side, or the latest figure against the same time of an earlier year."""
    first, last = pd.Timestamp(q.against), pd.Timestamp(q.against_to or q.against)
    if q.start:
        inside = lambda a, b: t.values[(t.values.index >= a) & (t.values.index <= b)]
        if pd.Timestamp(q.start) > t.last:
            raise CannotAnswer(f"EIA has not published {t.name} for {when(q.start, 'M')} yet. The latest figure is for {when(t.last, t.freq)}.", [f"{upper(t.name)} against {t.last.year - 1}"])
        now, then = inside(pd.Timestamp(q.start), end), inside(first, last)
        months = set(now.index.month)
        if t.freq == "M" and 0 < len(now) < len(then) and any(then.index.month.isin(months)):             # a year that is not over: the same months of both count
            then = then[then.index.month.isin(months)]
            w.assumptions.append(f"EIA's figures for {now.index[-1]:%Y} end in {now.index[-1]:%B}, so this compares the same months of both years.")
        if now.empty or then.empty:                                                 # EIA's weeks end on a Friday, so a single day takes the report before it
            now, then = (x if len(x) else t.values[[t.on(day_)]] for x, day_ in ((now, q.end or q.start), (then, last)))
    else:
        slot = season_week if t.freq == "W" else (lambda i: i.month.to_numpy())
        year = t.values[(t.values.index >= first) & (t.values.index <= last)]
        now, then = t.values[[end]], year[slot(year.index) == slot(pd.DatetimeIndex([end]))[0]].iloc[-1:]
        if then.empty:
            raise CannotAnswer(f"EIA has no figure for {t.name} at this time of {first:%Y}.")
    averaged = len(now) > 1 and len(then) > 1 and not MEASURES[t.measure].level
    if averaged:
        a, b, verb = _mean(w, t, now, "average of the later time"), _mean(w, t, then, "average of the earlier time"), "averaged"
        when_now, when_then = _span(now, t.freq), _span(then, t.freq)
    else:
        a, b, verb = t.figure(w, "value", now.index[-1]), t.figure(w, "value", then.index[-1]), t.was
        when_now, when_then = in_period(t, now.index[-1]), in_period(t, then.index[-1])
    level = MEASURES[t.measure].level                                                           # stocks are compared in barrels, and a rate in percent
    change = w.work(f"{t.name}, the later figure against the earlier one", "difference" if level else "percent_change", [a, b], ("points" if t.unit == "%" else t.unit) if level else "%", "The later figure against the earlier one", period=now.index[-1], freq=t.freq)
    gap = "the same as" if is_nil(change) else f"{change.size} {'more' if change.value > 0 else 'less'} than"
    w.lead(f"{upper(t.name)} {verb} {a} {when_now}, {gap} {when_then}, when {'they' if t.plural else 'it'} {verb} {b}.")
    if not q.start:
        _four_weeks(w, t, end, then.index[-1])
    if normal := against_normal(w, t, now.index[-1]):
        w.say(f"The {'latest figure is' if now.index[-1] == t.last else 'last of these figures was'} {normal}.")
    notice_of(w, t)
    w.charts.append(t.line_chart(w, t.values[(t.values.index >= then.index[0]) & (t.values.index <= now.index[-1])]))
    screen = SCREEN_OF.get(t.measure, "balance")
    w.link(links.SCREENS[screen], screen, product=t.product, region=t.region if t.region in REGIONS else "P2", freq=t.freq, at=q.end and end, params=_line(t, screen))
    return w.done()


def _span(s: pd.Series, freq: str) -> str:
    """"in 2025", or the first and the last period of a shorter stretch."""
    a, b = s.index[0], s.index[-1]
    whole = freq == "M" and len(s) == 12 and a.month == 1
    return f"in {a:%Y}" if whole else f"from {when(a, freq)} to {when(b, freq)}"


def _extreme(w: Writer, t: Track, s: pd.Series, low: bool) -> None:
    """The lowest or the highest figure of the time that the question names."""
    at, other = (s.idxmin(), s.idxmax()) if low else (s.idxmax(), s.idxmin())
    found, last = t.figure(w, "value", at), t.figure(w, "value", s.index[-1])
    w.lead(f"The {'lowest' if low else 'highest'} figure for {t.name} from {when(s.index[0], t.freq)} to {when(s.index[-1], t.freq)} was {found}, {in_period(t, at)}.")
    w.say(f"The {'highest' if low else 'lowest'} was {t.figure(w, 'value', other)}, {in_period(t, other)}.")
    if at != s.index[-1]:
        w.say(f"{they(t)} {t.was} {last} {in_period(t, s.index[-1])}.")
    if normal := against_normal(w, t, at):
        w.say(f"The {'lowest' if low else 'highest'} figure was {normal}.")


def _record(w: Writer, t: Track, at: pd.Timestamp, low: bool, asked: bool = False) -> None:
    """The lowest or highest figure EIA has ever published for the line."""
    known = t.values[t.values.index <= at]
    extreme = known.idxmin() if low else known.idxmax()
    record, now, word = t.figure(w, "value", extreme), t.figure(w, "value", at), "low" if low else "high"
    if asked and extreme != at:
        w.lead(f"No: {t.name} {t.was} {now} {in_period(t, at)}. The record {word} is {record}, {in_period(t, extreme)}.")
    else:
        w.lead(f"{f'Yes: the' if asked else 'The'} record {word} for {t.name} is {record}, {in_period(t, extreme)}.")
    w.say(f"EIA's {'weekly' if t.freq == 'W' else 'monthly'} record starts in {known.index[0]:%Y}.")
    if extreme == at:
        w.say("That is the latest figure.")
    else:
        gap = w.work(f"{t.name}, gap to the record {word}", "difference", [now, record], "points" if t.unit == "%" else t.unit, f"Latest figure minus the record {word}", period=at)
        w.say(f"That is {gap.size} {'above' if low else 'below'} the record." if asked and not is_nil(gap) else f"{they(t)} {t.was} {now} {in_period(t, at)}, {'level with the record' if is_nil(gap) else f'{gap.size} ' + ('above' if low else 'below') + ' that record'}.")
    if normal := against_normal(w, t, at):
        w.say(f"The latest figure is {normal}.")


def _last_past(w: Writer, t: Track, at: pd.Timestamp, level: float, below: bool) -> None:
    """The last time a line stood below, or above, a level that the question names."""
    known, side = t.values[t.values.index <= at], "below" if below else "above"
    hits, limit = known[known < level] if below else known[known > level], w.given("Level in the question", level, t.unit, "The level in your question")
    now = t.figure(w, "value", at)
    if hits.empty:
        w.lead(f"{upper(t.name)} {'have' if t.plural else 'has'} never been {side} {limit.typed} in EIA's {'weekly' if t.freq == 'W' else 'monthly'} record, which starts in {known.index[0]:%Y}.")
        extreme = known.idxmin() if below else known.idxmax()
        w.say(f"The closest was {t.figure(w, 'value', extreme)} {in_period(t, extreme)}.")
    elif hits.index[-1] == known.index[-1]:
        since = known.index[known.index > (known.index[known >= level][-1] if below and (known >= level).any() else known.index[known <= level][-1] if not below and (known <= level).any() else known.index[0])]
        w.lead(f"{upper(t.name)} {'are' if t.plural else 'is'} {side} {limit.typed} now: {now} {in_period(t, at)}.")
        if len(since):
            w.say(f"{they(t)} {'have' if t.plural else 'has'} been since {when(since[0], t.freq)}.")
        return
    else:
        last = hits.index[-1]
        w.lead(f"{upper(t.name)} {t.was} last {side} {limit.typed} {in_period(t, last)}, at {t.figure(w, 'value', last)}.")
    w.say(f"{they(t)} {t.was} {now} {in_period(t, at)}.")
    if normal := against_normal(w, t, at):
        w.say(f"The latest figure is {normal}.")


def _last_time(w: Writer, t: Track, at: pd.Timestamp, low: bool) -> None:
    """The last year that was lower, or higher, at the same point of the season."""
    slot = (lambda i: season_week(i)) if t.freq == "W" else (lambda i: i.month.to_numpy())
    known = t.values[t.values.index <= at]
    same = known[slot(known.index) == slot(pd.DatetimeIndex([at]))[0]]
    now, earlier = same.iloc[-1], same[same.index.year < at.year]
    if earlier.empty:
        raise CannotAnswer(f"There are no earlier years to compare {t.name} with.")
    hits = earlier[earlier <= now] if low else earlier[earlier >= now]
    value, word, season = t.figure(w, "value", at), "lower" if low else "higher", "week" if t.freq == "W" else "month"
    if hits.empty:
        extreme = earlier.idxmin() if low else earlier.idxmax()
        w.lead(f"{upper(t.name)} have never been {word} at this time of year in EIA's record, which starts in {earlier.index[0]:%Y}. They are {value} now." if t.plural else
               f"{upper(t.name)} has never been {word} at this time of year in EIA's record, which starts in {earlier.index[0]:%Y}. It is {value} now.")
        w.say(f"The closest was {t.figure(w, 'value', extreme)} in {when(extreme, t.freq)}.")
        return
    then = hits.index[-1]
    w.lead(f"{upper(t.name)} {t.was} last {word} at this time of year in {then:%Y}: {t.figure(w, 'value', then)} in {when(then, t.freq)}, against {value} in {when(at, t.freq)}.")
    between = earlier[earlier.index > then]
    if len(between):
        nearest = between.idxmin() if low else between.idxmax()
        w.say(f"Since then, the {'lowest' if low else 'highest'} figure for this {season} was {t.figure(w, 'value', nearest)} in {when(nearest, t.freq)}.")
    if normal := against_normal(w, t, at):
        w.say(f"The latest figure is {normal}.")


# ---------------------------------------------------------------------------
# A comparison
# ---------------------------------------------------------------------------
class CompareInputs(Inputs):
    products: Annotated[tuple[ProductChoice, ...], Field(min_length=1, max_length=6)]
    regions: Annotated[tuple[RegionChoice, ...], Field(min_length=1, max_length=9)]
    measures: Annotated[tuple[MeasureChoice, ...], Field(min_length=1, max_length=4)]
    at: date | None = None
    freq: FreqChoice | None = None
    rank: Literal["high", "low"] | None = None
    net: bool = False               # the first figure minus the second one, for net exports and net imports
    keep: Literal["below", "above"] | None = None                               # only the lines below, or above, one level
    than: RegionChoice | None = None                                            # the region that sets the level
    threshold: Annotated[float, Field(ge=0, le=100_000)] | None = None          # or the level itself, in the unit of the figure


def fill_compare(d: Draft) -> None:
    r = d.r
    if r.has("net_trade"):
        d.put("net", True)
    measures = tuple(m for m in r.measures if m in MEASURES)[:4]
    if "spr" in measures and not r.side:                                # "commercial crude vs SPR": the stocks beside the reserve, which exists for the country only
        measures = ("stocks", "spr") if len(measures) == 1 else measures
        r.regions = r.regions or ["US"]
    if r.side and not r.than:                                           # "less than 20 days", "above 95%": the unit says which figure is meant
        size = next((s for s in r.sizes if s.unit in {"MMbbl", "kb/d", "%"}), None)
        if r.cover or size and size.unit == "%" and set(measures) <= {"runs", "utilization"}:
            measures = ("days_supply",) if r.cover else ("utilization",)
            r.measures = list(measures)
        d.put("threshold", r.cover or size.value)
    if r.side:
        d.put("keep", "below" if r.side == "low" else "above")
        if r.than:
            d.put("than", r.than)
    if not measures:
        measures = (_measure(d, default="stocks"),)
        d.values.pop("measure", None)
        d.assume("The question did not name a figure, so this compares stocks.")
    d.put("measures", measures, "question" if r.measures else "default")
    if d.chosen("product", tuple(PRODUCTS)) or not r.products and not set(measures) <= OF_REFINERIES and not r.has("all_products"):
        product = d.product(tuple(PRODUCTS), what="BARREL")
        d.values.pop("product", None)
        products, origin = (product,) if product else (), d.origins.pop("product", "question")
    else:
        products, origin = tuple(CORE_PRODUCTS) if r.has("all_products") else tuple(r.products[:6]) or ("CRUDE",), "question"
    d.put("products", products, origin)
    regions = tuple(r.regions)
    one_line = len(products) == 1 and len(measures) == 1
    if d.chosen("region", tuple(REGIONS)):
        regions = (d.choices["region"],)
    if r.side and r.than:                                               # the others are compared with that region
        regions = PADDS if r.than in PADDS else SUBPADDS if r.than in SUBPADDS else regions
    elif r.has("all_regions") or (one_line and len(regions) < 1):
        regions = PADDS
    elif one_line and regions == ("P1",) and r.has("part") and measures == ("stocks",):         # the only region that EIA splits, and for stocks only
        regions = SUBPADDS
    elif one_line and len(regions) == 1 and r.has("which", "rank"):
        if regions[0] != "US":
            d.assume(f"This compares {place_text(regions[0])} with the other regions.")
        regions = PADDS
    if not regions:
        region = d.region(tuple(REGIONS), default="US" if r.has("net_trade") else None, what="BARREL")
        d.values.pop("region", None)
        d.origins.pop("region", None)
        regions = (region,) if region else ()
    d.put("regions", regions, "question" if r.regions or r.has("all_regions") else "default")
    if r.has("rank", "which") and len(regions) > 1 and not r.side:
        d.put("rank", "low" if r.has("small") or "low" in (r.standing, r.extreme) and not r.has("spare") or r.has("spare") and r.extreme != "low" else "high")          # the most spare capacity is the lowest utilization
    weekly = d.r.ago and all(_is_weekly(d.repo, p, x, m) for p in d.values.get("products") or () for x in d.values.get("regions") or () for m in d.values.get("measures") or ())
    d.at("W" if weekly else "M")
    d.freq()


def compare(repo: Repo, q: CompareInputs) -> Findings:
    w = Writer(repo)
    wanted = [(p, r, m) for m in q.measures for p in q.products for r in q.regions]
    if len(wanted) > 24:
        raise ValueError("That is too many lines to compare at once. Name one product, one region or one figure.")
    freq = q.freq or ("W" if all(_is_weekly(repo, *x) for x in wanted) else "M")
    tracks, missing = [], []
    for p, r, m in wanted:
        try:
            t = find(repo, p, r, m, freq)
        except CannotAnswer as e:
            missing.append(e.reason)
            continue
        if t.freq == freq and all(t.name != x.name for x in tracks):
            tracks.append(t)
        if "spr" in q.measures and (p, m) == ("CRUDE", "stocks"):       # beside the reserve, "US crude stocks" could mean both together
            t.name = t.name.replace("crude stocks", "commercial crude stocks")
    if len(tracks) < 2:
        raise CannotAnswer(missing[0] if missing else "There is only one line to show, so there is nothing to compare.", ["Compare Gulf Coast gasoline production with exports."])
    # EIA leaves out a month with nothing to report. One silent line must not take the others back in time.
    for at in sorted({t.on(q.at) for t in tracks}, reverse=True):
        if len(here := [t for t in tracks if at in t.values.index]) >= max(2, (len(tracks) + 1) // 2):
            break
    if len(here) < 2:
        raise CannotAnswer("EIA has no month with a figure for two of these lines, so there is nothing to compare.", ["Compare Gulf Coast gasoline production with exports."])
    silent, tracks = [t for t in tracks if t not in here], here
    missing += [f"EIA reported no {t.name} for {when(at, freq)}." for t in silent]
    late = not_yet_published(repo, freq, q.at)
    figures = [t.figure(w, "value", at) for t in tracks]
    (_held_against if q.keep else _compared)(w, q, tracks, figures, at, late)
    w.table = _comparison_table(w, tracks, figures, at)
    for unit in dict.fromkeys(t.unit for t in tracks):
        w.charts.append(_comparison_chart(repo, [t for t in tracks if t.unit == unit], unit, at, ranked=bool(q.rank or q.keep)))
    if freq == "M" and q.freq is None:
        w.limits.append("This uses monthly data, because EIA does not publish every line of this comparison weekly.")
    w.limits += [m for m in dict.fromkeys(missing)][:3]
    for t in tracks:
        notice_of(w, t)
    first = tracks[0]
    screen = SCREEN_OF.get(first.measure, "balance")
    w.link(links.SCREENS[screen], screen, product=first.product, region=first.region, freq=freq, at=q.at and at)
    return w.done()


def _held_against(w: Writer, q: CompareInputs, tracks: list[Track], figures: list[Shown], at: pd.Timestamp, late: str | None) -> None:
    """The lines below, or above, one level: a figure in the question, or the figure of one region."""
    own = next((i for i, t in enumerate(tracks) if t.region == q.than), None) if q.than else None
    if q.than and own is None:
        raise CannotAnswer(f"EIA has no figure for {place_text(q.than)} here, so there is nothing to compare the others with.", ["Compare distillate stocks across all regions."])
    others = [(t, f) for i, (t, f) in enumerate(zip(tracks, figures)) if i != own and f.value is not None]
    limit = figures[own] if own is not None else w.given("Level in the question", q.threshold or 0.0, tracks[0].unit, "The level in your question")
    hits = sorted(((t, f) for t, f in others if (f.value < limit.value if q.keep == "below" else f.value > limit.value)), key=lambda x: x[1].value if q.keep == "below" else -x[1].value)
    first, noun, places = tracks[0], MEASURES[tracks[0].measure].noun, len({t.region for t in tracks}) > 1
    name = lambda t: place_text(t.region) if places else t.name
    below, fuel = q.keep == "below", product_text(first.product)
    if own is not None:                                                 # "had lower distillate stocks than the East Coast (27.5 MMbbl)"
        what = f"{'fewer' if below else 'more'} days of supply of {fuel}" if first.unit == "days" else f"{'lower' if below else 'higher'} {noun if first.measure in OF_REFINERIES else f'{fuel} {noun}'}"
        test = f"{what} than {place_text(q.than)} ({limit})"
    else:                                                               # "had less than 20 days of supply of gasoline", "had refinery utilization above 95%"
        test = (f"{'less' if below else 'more'} than {limit.typed} of supply of {fuel}" if first.unit == "days" else f"{'less' if below else 'more'} than {limit.typed} of {fuel} in stock" if first.measure == "stocks" else
                f"{noun if first.measure in OF_REFINERIES else f'{fuel} {noun}'} {'below' if below else 'above'} {limit.typed}")
    start, many = f"{late} " if late else "", ("other regions" if own is not None else "regions") if places else "lines"
    if not hits:
        near = min(others, key=lambda x: abs(x[1].value - limit.value))
        w.lead(f"{start}None of the {_WORDS.get(len(others), len(others))} {many} had {test} in {when(at, first.freq)}. The closest was {name(near[0])}, with {near[1]}.")
    else:
        count = upper(_WORDS.get(len(hits), "one" if len(hits) == 1 else str(len(hits))))
        w.lead(f"{start}{count} of the {_WORDS.get(len(others), len(others))} {many} had {test} in {when(at, first.freq)}: {listed([f'{name(t)} ({f})' for t, f in hits])}.")
    rest = [(t, f) for t, f in others if (t, f) not in hits]
    if rest and hits:
        w.say(f"The {'others were' if len(rest) > 1 else 'other was'} {listed([f'{name(t)} ({f})' for t, f in rest])}.")
    for t, f in hits[:2]:
        if normal := against_normal(w, t, at):
            w.say(f"{upper(t.name)} {'are' if t.plural else 'is'} {normal}.")
    w.suggestions += _ask_next(hits[0][0] if hits else first)


def _is_weekly(repo: Repo, product: str, region: str, measure: str) -> bool:
    try:
        return find(repo, product, region, measure).freq == "W"
    except CannotAnswer:
        return True             # it does not decide the frequency


def _ask_next(t: Track) -> list[str]:
    """Good next questions about one line: how tight the market is, or who is on the other side of the trade."""
    market = market_text(t.product, t.region)
    if t.measure in {"stocks", "days_supply"} and t.product in CORE_PRODUCTS and t.region in {*PADDS, "US"}:
        return [f"How tight is {market}?", f"What usually happens to {market} stocks at this time of year?"]
    if t.measure in {"exports", "imports"} and t.region in {*PADDS, "US"}:
        return [f"Where do {market} exports go?" if t.measure == "exports" else f"Where do {market} imports come from?"]
    if t.measure == "production" and t.region in {*PADDS, "US"}:
        return [f"What is {region_text(t.region)} refinery utilization?"]
    return []


def _compared(w: Writer, q: CompareInputs, tracks: list[Track], figures: list[Shown], at: pd.Timestamp, late: str | None) -> None:
    lead = f"{late} " if late else ""
    freq = tracks[0].freq
    if q.net and len(tracks) == 2 and None not in (figures[0].value, figures[1].value):
        (a, b), (x, y) = tracks, figures
        net = w.work(f"{a.name} minus {b.name}", "difference", [x, y], a.unit, f"{upper(a.name)} minus {b.name}")
        w.lead(f"{lead}{upper(market_text(a.product, a.region))} net {MEASURES[a.measure].noun} were {net} in {when(at, freq)}: {MEASURES[a.measure].noun} of {x} minus {MEASURES[b.measure].noun} of {y}.")
        for t in tracks:
            if normal := against_normal(w, t, at):
                w.say(f"{upper(t.name)} are {normal}.")
        return
    order = sorted(range(len(tracks)), key=lambda i: (figures[i].value is None, -(figures[i].value or 0)))
    if len(q.regions) > 2 or q.rank or len(tracks) > 2:
        if len({t.unit for t in tracks}) > 1:
            w.lead(f"{lead}In {when(at, freq)}, " + listed([f"{t.name} {t.was} {f}" for t, f in zip(tracks, figures)]) + ".")
            return
        if q.rank == "low":
            order = [i for i in order[::-1] if figures[i].value is not None]
        first, second = order[0], order[1]
        what = tracks[first].name
        w.lead(f"{lead}{upper(what)} {tracks[first].was} the {'lowest' if q.rank == 'low' else 'highest'} of the {len(tracks) if len(tracks) > 9 else _WORDS[len(tracks)]}, at {figures[first]} in {when(at, freq)}.")
        w.say(f"Next {'were' if tracks[second].plural else 'was'} {tracks[second].name}, at {figures[second]}.")
        normal = {i: against_normal(w, t, at) for i, t in enumerate(tracks)}
        if normal[first]:
            w.say(f"{upper(what)} {'are' if tracks[first].plural else 'is'} {normal[first]}.")
        gaps = {i: abs(t.figure(w, "deviation" if t.unit == "%" else "deviation_pct", at).value or 0) for i, t in enumerate(tracks) if t.has("deviation", at)}
        far = max(gaps, key=gaps.__getitem__, default=first)                # the largest market is rarely the one that stands out
        if far != first and normal[far]:
            w.say(f"Furthest from normal {'are' if tracks[far].plural else 'is'} {tracks[far].name}, {normal[far]}.")
        w.suggestions += _ask_next(tracks[far])
        return
    (a, b), (x, y) = tracks, figures
    small, large = (0, 1) if (x.value or 0) < (y.value or 0) else (1, 0)
    if a.unit != b.unit or None in (x.value, y.value) or min(x.value, y.value) <= 0:
        w.lead(f"{lead}In {when(at, freq)}, {a.name} {a.was} {x} and {b.name} {b.was} {y}.")
    elif a.unit == "%":                         # a share of a share means little, so this gives the gap
        gap = w.work(f"{a.name} minus {b.name}", "difference", [x, y], "points", f"{upper(a.name)} minus {b.name}")
        w.lead(f"{lead}{upper(a.name)} {a.was} {x} in {when(at, freq)}, and {_second_name(a, b)} {b.was} {y}. {'There is no gap' if is_nil(gap) else f'The gap is {gap.size}'}.")
    else:
        share = w.work(f"{tracks[small].name} as a share of {tracks[large].name}", "percent_of", [figures[small], figures[large]], "%", f"{upper(tracks[small].name)} divided by {tracks[large].name}")
        w.lead(f"{lead}{upper(a.name)} {a.was} {x} in {when(at, freq)}, and {_second_name(a, b)} {b.was} {y}. {upper(_short(tracks[small], tracks[large]))} {'equal' if tracks[small].plural else 'equals'} {share} of "
               f"{_short(tracks[large], tracks[small])}.")
    for t in tracks:
        if normal := against_normal(w, t, at):
            yoy = t.figure(w, "yoy", at) if t.has("yoy", at) else None
            w.say(f"{upper(t.name)} {'are' if t.plural else 'is'} {normal}{'' if yoy is None or is_nil(yoy) else f', and {yoy.size} ' + ('higher' if yoy.value > 0 else 'lower') + ' than a year earlier'}.")
    w.suggestions += list(dict.fromkeys(x for t in tracks for x in _ask_next(t)))[:3]


_WORDS = {2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine"}


def _second_name(a: Track, b: Track) -> str:
    """The second line without the words it shares with the first."""
    return MEASURES[b.measure].noun if (a.product, a.region) == (b.product, b.region) and b.measure not in OF_REFINERIES else b.name


def _short(t: Track, other: Track) -> str:
    """The line without the words it shares with the other one. It keeps the noun, so the verb agrees."""
    noun = MEASURES[t.measure].noun
    if t.measure == "retail" or "spr" in {t.measure, other.measure} or t.region not in REGIONS or other.region not in REGIONS:          # "61% of stocks" does not say which
        return t.name
    if (t.product, t.region) == (other.product, other.region):
        return noun
    if t.measure == other.measure and t.product == other.product:
        return f"{region_text(t.region)} {noun}"
    if t.measure == other.measure and t.region == other.region:
        return f"{product_text(t.product)} {noun}"
    return t.name


def _comparison_table(w: Writer, tracks: list[Track], figures: list[Shown], at: pd.Timestamp) -> AssistantTable:
    units = {t.unit for t in tracks}
    unit = tracks[0].unit if len(units) == 1 else None
    columns = [AssistantColumn(id="line", label="Line", kind="text"), AssistantColumn(id="value", label="Value", unit=unit), AssistantColumn(id="change", label="Change", unit=unit, kind="change"),
               AssistantColumn(id="avg", label="Five-year average", unit=unit), AssistantColumn(id="deviation", label="Against average", unit=unit, kind="change"),
               AssistantColumn(id="yoy", label="On the year", unit=unit, kind="change")]
    if unit is None:
        columns.append(AssistantColumn(id="unit", label="Unit", kind="text"))
    rows = []
    for t, f in zip(tracks, figures):
        cells = [AssistantCell(text=t.title), cell(f), *[cell(t.figure(w, c, at)) if t.has(c, at) else AssistantCell() for c in ("change", "avg", "deviation", "yoy")]]
        if unit is None:
            cells.append(AssistantCell(text=t.unit))
        source = AssistantSource(path=links.api(w.repo, "/seasonal", key=t.key, at=at)) if t.key else None
        to = links.screen(SCREEN_OF.get(t.measure, "balance"), as_of=w.repo.as_of, product=t.product, region=t.region, freq=t.freq)
        rows.append(AssistantRow(id=f"{t.product}.{t.region}.{t.measure}", cells=cells, source=source, to=to))
    return AssistantTable(title=f"Side by side, {when(at, tracks[0].freq)}", columns=columns, rows=rows)


def cell(x: Shown) -> AssistantCell:
    """A table cell that opens the same way as the figure in the sentence."""
    f = x.figure
    return AssistantCell(value=f.value, data_class=f.data_class, ref=f.ref, field=f.source.field if f.source else None, figure=f.id)


def _comparison_chart(repo: Repo, tracks: list[Track], unit: str, at: pd.Timestamp, ranked: bool):
    if ranked and len(tracks) > 2:
        order = sorted(tracks, key=lambda t: -float(t.values.get(at, np.nan)) if at in t.values.index else 0)
        return AssistantBarChart(title=f"{when(at, tracks[0].freq)}", unit=unit, categories=[t.title for t in order], horizontal=True,
                                 series=[AssistantBars(id="value", name="Value", values=[t.values.get(at) for t in order])])
    start = at - pd.DateOffset(years=5)
    lines: list[Line] = [line_from(t.values[(t.values.index >= start) & (t.values.index <= at)], f"{t.product}.{t.region}.{t.measure}", t.title, unit, t.cls, key=t.key) for t in tracks]
    return AssistantLineChart(title=f"Five years to {when(at, tracks[0].freq)}", unit=unit, lines=lines)


# ---------------------------------------------------------------------------
# A whole balance
# ---------------------------------------------------------------------------
class BalanceInputs(Inputs):
    product: ProductChoice
    region: Literal[("US", *PADDS)]                                             # type: ignore[valid-type]
    freq: FreqChoice = "M"
    at: date | None = None


def fill_balance(d: Draft) -> None:
    product = d.product(tuple(p for p in PRODUCTS if B.supported(p, "P1", "M")), what="The balance")
    region = d.region(what="The balance")
    p = d.r.period
    weekly = d.r.has("weekly", "previous_week") or (p is not None and p.kind == "day")
    d.put("freq", "W" if weekly and product and region and B.supported(product, region, "W") else "M", "question" if weekly or p else "default")
    d.at()


def balance(repo: Repo, q: BalanceInputs) -> Findings:
    if without_stocks(repo, q.product, q.region, q.freq):
        raise no_balance(q.product, q.region)
    w, b = Writer(repo), B.get_balance(repo, q.product, q.region, q.freq)
    index = b.values.index if q.at is None else b.values.index[b.values.index <= pd.Timestamp(q.at)]
    if not len(index):
        raise CannotAnswer(f"EIA has no {product_text(q.product)} balance that old for {place_text(q.region)}.")
    at = index[-1]
    stats = B.summarise(b, at)

    def fig(row: str, column: str | None = None) -> Shown:
        label = f"{market_text(q.product, q.region)}, {b.row(row).label.lower()}"
        value = stats[row]["current" if column is None else column]
        return w.figure(label, value, b.unit(row), b.row(row).data_class if column is None else "DERIVED", period=at, freq=q.freq, ref=balance_ref(b, row, at, column))

    change, end = fig("stock_change"), fig("stocks_end")
    late = not_yet_published(repo, q.freq, q.at)
    lead = f"{late} " if late else ""
    w.lead(f"{lead}{upper(market_text(q.product, q.region))} stocks {rose(change, 'built at', 'drew at')} in {when(at, q.freq)} and ended at {end}.")
    w.say(f"Supply was {fig('total_supply')} and use was {fig('total_disposition')}.")
    biggest = max((r for r in b.rows if r.sign > 0), key=lambda r: stats[r.id]["current"] or 0)
    w.say(f"The largest source was {biggest.label.lower()}, at {fig(biggest.id)}.")
    columns = [("current", "This period", "number"), ("previous", "Previous", "number"), ("change", "Change", "change"), ("year_ago", "Year ago", "number"), ("avg", "Five-year average", "number"),
               ("vs_avg", "Against average", "change")]
    rows = []
    for r in b.rows:
        cells = [AssistantCell(text=r.label), AssistantCell(text=b.unit(r.id))]
        for c, _, _ in columns:
            v = stats[r.id][c]
            cells.append(AssistantCell(value=v, data_class=None if v is None else r.data_class if c == "current" else "DERIVED", ref=balance_ref(b, r.id, at, None if c == "current" else c)))
        rows.append(AssistantRow(id=r.id, cells=cells))
    w.table = AssistantTable(title=f"{upper(market_text(q.product, q.region))} balance, {when(at, q.freq)}", rows=rows,
                             columns=[AssistantColumn(id="line", label="Line", kind="text"), AssistantColumn(id="unit", label="Unit", kind="text"),
                                      *[AssistantColumn(id=c, label=label, kind=kind) for c, label, kind in columns]])     # type: ignore[arg-type]
    steps = [AssistantStep(id=s["id"], label=s["label"], value=s["value"], type=s["type"]) for s in B.waterfall(b, at)]
    path = links.api(repo, "/balance/waterfall", product=q.product, region=q.region, freq=q.freq, at=at)
    w.charts.append(AssistantWaterfallChart(title="From opening to closing stocks", unit="MMbbl", steps=steps, source=AssistantSource(path=path)))
    w.limits += b.notes
    w.link("Supply and demand", "balance", product=q.product, region=q.region, freq=q.freq, at=q.at and at)
    w.suggestions += [f"Why are {market_text(q.product, q.region)} stocks changing?", f"Compare {market_text(q.product, q.region)} production with demand."]
    return w.done()


TOOLS = (
    Tool("look_up", "Look up a figure", "One published figure with its change, last year and the five-year average.", "series", LevelInputs, fill_level, level,
         examples=("What are Gulf Coast gasoline stocks?", "How much jet fuel did the US export in September 2026?", "What is Gulf Coast refinery utilization?")),
    Tool("history", "Chart a history", "One line over time, with its high and low, its largest weekly changes, or the last time it was this low.", "chart", HistoryInputs, fill_history, history,
         examples=("Plot Midwest crude stocks since 2020.", "What was the biggest weekly draw in US distillate since 2020?", "When were East Coast distillate stocks last this low?")),
    Tool("compare", "Compare lines", "Two or more figures, products or regions side by side.", "query", CompareInputs, fill_compare, compare,
         examples=("Compare Gulf Coast gasoline production with exports.", "Which regions have less than 20 days of gasoline?", "Compare distillate stocks across all regions.")),
    Tool("balance", "Show a balance", "Every line of supply and use for one market, and how it moved stocks.", "balance", BalanceInputs, fill_balance, balance,
         examples=("Show the East Coast distillate balance.",)),
)
__all__ = ["TOOLS", "AnyRegion", "MeasureChoice", "cell", "fill_level"]
