"""How far to trust BARREL: the record of its forecasts, the checks on its data, and what EIA revised.

Other parts of BARREL keep these records. This file reads them and adds nothing of its own, so the
answer to "can I trust this?" is the same here as on the screens that show the record.
"""

from __future__ import annotations

from typing import Any, Literal

import pandas as pd

from ..api.schemas import Line
from ..core.taxonomy import DataClass
from ..store.repo import Repo
from . import links
from .answer import (AssistantBand, AssistantBarChart, AssistantBars, AssistantCell, AssistantColumn, AssistantLineChart, AssistantRow, AssistantTable, AssistantWorking, CannotAnswer, Findings, Writer, day, listed,
                     market_text, place_text, product_text, region_text, upper, when, with_unit)
from .endpoints import Page, offered, read
from .phrases import is_nil, rule_text
from .tool import MAIN_REGIONS, CoreProduct, Draft, Inputs, MainRegion, Tool
from .tools_markets import FORECAST_OF, ForecastMeasure

RECORD, BACKTEST, REPORT, MODELS = ("forecasts", "/forecast/validation"), ("nowcast", "/nowcast/history"), ("nowcast", "/nowcast"), ("nowcast", "/monitoring")
CHECKS, REVISIONS, LEDGER, CALIBRATION = ("data", "/data/checks"), ("data", "/data/revisions"), ("nowcast", "/ledger"), ("refining", "/refining/calibration")
WEEKLY = ("data", "/data/weekly-against-monthly")
#: Lines that EIA publishes every week and again every month: the word in a question, the lines of the balance that hold it, and its name after a market.
BOTH_WAYS = {"demand": (("product_supplied",), "implied demand"), "stocks": (("stocks_end", "stocks_commercial"), "stocks"), "production": (("refinery_production", "field_production", "biofuel_production"), "production"), "imports": (("imports",), "imports"),
             "exports": (("exports",), "exports"), "runs": (("refinery_inputs",), "crude runs"), "utilization": (("utilization",), "refinery utilization")}
NOUNS = {"stocks": "stocks", "product_supplied": "demand", "production": "production", "imports": "imports", "exports": "exports", "refinery_inputs": "crude runs", "utilization": "refinery utilization"}
OF_REFINERIES = {"refinery_inputs", "utilization"}
AHEAD = {1: "one week ahead", 4: "four weeks ahead", 8: "eight weeks ahead", 12: "twelve weeks ahead"}
ASK = ["How accurate are the forecasts of East Coast distillate stocks?", "How accurate are the estimates of the next report?"]


# ---------------------------------------------------------------------------
# The record of the forecasts
# ---------------------------------------------------------------------------
class AccuracyInputs(Inputs):
    of: Literal["forecast", "report", "ledger", "refining"] = "forecast"      # the forecast of the weeks ahead, the estimate made before each report, the ledger of those estimates, or the refinery model
    measure: ForecastMeasure = "stocks"
    product: CoreProduct | None = None                  # None: every product
    region: MainRegion | None = None
    weeks: Literal[1, 4, 8, 12] = 4


#: Answers that "how accurate is it?" can point at, and which record that is.
_POINTS_AT = {"forecast": "forecast", "next_report": "report", "accuracy": None}


def fill_accuracy(d: Draft) -> None:
    r, tool = d.r, d.context.previous_tool
    if r.has("process_model") or r.has("it") and tool in {"refinery_run", "refinery_margin"} and not r.names_a_line:
        d.put("of", "refining")
        return
    if r.has("ledger"):
        d.put("of", "ledger")
        return
    before = d.context.previous if tool in _POINTS_AT and r.has("it", "here") and not r.names_a_line else {}
    if before:
        d.put("of", _POINTS_AT[tool] or before.get("of", "forecast"), "previous")
        for name in ("measure", "product", "region", "weeks"):
            if before.get(name) is not None:
                d.put(name, before[name], "previous")
        return
    if r.has("steo"):
        d.caution("BARREL keeps a record of its own forecasts, not of EIA's outlook.")
    report = r.has("nowcast", "next_out", "estimate")
    d.put("of", "report" if report else "forecast", "question")
    said = next((FORECAST_OF[m] for m in r.measures if m in FORECAST_OF), None)
    if report and said == "refinery_inputs":
        said = "utilization"
    if report and said not in {None, "stocks", "utilization"}:
        raise CannotAnswer("Before a report, BARREL estimates stocks and refinery utilization only.", ASK)
    if r.measures and not said:
        raise CannotAnswer("BARREL does not forecast that figure, so it has no record to show.", ASK)
    d.put("measure", said or "stocks", "question" if said else "default")
    if said in OF_REFINERIES:
        d.put("product", "CRUDE")
    else:
        d.product(optional=True, what="The record of the forecasts")
    d.region(MAIN_REGIONS, optional=True, what="The record of the forecasts")
    if report and ("product" in d.values or "region" in d.values):              # the record of the estimates is kept for one figure at a time
        if "product" not in d.values:
            d.product(default="DISTILLATE", what="The record of the estimates")
        if "region" not in d.values:
            d.region(MAIN_REGIONS, default="US", what="The record of the estimates")
    if not said and (not report or "product" in d.values):                     # without a market, the record of the estimates covers the five main figures
        d.assume("The question did not name a figure, so this uses stocks.", "measure")
    if pressed := d.chosen("weeks", [str(h) for h in AHEAD]):
        d.put("weeks", int(pressed), "choice")
    elif r.ahead_weeks:
        d.put("weeks", min(AHEAD, key=lambda h: abs(h - r.ahead_weeks)))
    elif not report and {"product", "region"} <= set(d.values):
        d.put("weeks", 4, "default")
        d.assume("The question did not say how far ahead, so this looks at the forecasts made four weeks ahead.", "weeks")
        d.ask("weeks", "Another distance?", [(str(h), upper(text)) for h, text in AHEAD.items() if h != 4], required=False)


def accuracy(repo: Repo, q: AccuracyInputs) -> Findings:
    w = Writer(repo)
    if q.of == "refining":
        return _refinery_model(w, repo)
    if q.of == "ledger":
        return _ledger(w, repo)
    if q.of == "forecast":
        page = read(repo, *RECORD, measure=q.measure, product=q.product, region=q.region, horizon=q.weeks)
        if not page.get("rows"):
            raise CannotAnswer("BARREL makes no weekly forecast for that figure, so it has no record to show.", ASK)
        (_one_series if q.product and q.region else _every_series)(w, repo, page, q)
        w.limits += [page.get("note") or "", page.get("limitations[0]"), page.get("limitations[3]")]
        w.suggestions += [ASK[1], "Where will East Coast distillate stocks be in four weeks?"]
        w.suggestions += [ASK[0]] if not (q.product and q.region) else ["How accurate are BARREL's forecasts?"]
    else:
        (_one_estimate if q.product else _every_estimate)(w, repo, q)
        w.suggestions += ["What will the next EIA report show?", "How accurate are BARREL's forecasts?"]
    measure = q.measure if q.measure != "stocks" else ""
    if q.of == "report":
        w.link("Forecasts, next report", "forecasts", product=q.product, region=q.region, params={links.MEASURE: measure})
    else:
        w.link("Forecasts, accuracy", "forecasts", product=q.product, region=q.region, params={links.TAB: "accuracy", links.MEASURE: measure, links.AHEAD: str(q.weeks) if q.weeks and q.weeks != 4 else ""})
    return w.done()


def _refinery_model(w: Writer, repo: Repo) -> Findings:
    """How close the refinery model comes to the yields that EIA reports, on months that nobody could tune it on."""
    if not offered(*CALIBRATION):
        raise CannotAnswer("The refinery model is not installed here, so there is no test of it.", ASK)
    page = read(repo, *CALIBRATION)
    x = page.data
    if x.verdict is None:
        raise CannotAnswer(x.reason or "BARREL has no test of the refinery model for this date.", ASK)
    page.quote(w, "verdict.headline", lead=True)
    for i in range(min(4, len(x.verdict.points))):
        page.quote(w, f"verdict.points[{i}]")
    for i in range(min(2, len(x.verdict.weak))):
        page.quote(w, f"verdict.weak[{i}]")
    last = max(s.year for s in x.scores)
    rows = [(i, s) for i, s in enumerate(x.scores) if s.year == last]
    cell = lambda i, s, f: AssistantCell(value=getattr(s, f), data_class=DataClass.DERIVED, field=f"scores[{i}].{f}") if getattr(s, f) is not None else AssistantCell()
    w.table = AssistantTable(title=f"Average miss of the refinery model in {last}, over the five regions", source=page.source(), note="In points of crude. A simple guess repeats last year's yields, or uses the US average everywhere.", columns=[
        AssistantColumn(id="name", label="Product", kind="text"), AssistantColumn(id="model", label="Model", unit="points"), AssistantColumn(id="year", label="Last year's yields", unit="points"), AssistantColumn(id="us", label="US average yields", unit="points")],
        rows=[AssistantRow(id=s.id, cells=[AssistantCell(text=s.name), cell(i, s, "model"), cell(i, s, "year_before"), cell(i, s, "us_average")]) for i, s in rows])
    main = [s for _, s in rows if s.main]
    w.charts.append(AssistantBarChart(title=f"Average miss by product, {last}", unit="points", categories=[s.name for s in main], source=page.source("scores"), series=[
        AssistantBars(id="model", name="Model", values=[s.model for s in main]), AssistantBars(id="year", name="Last year's yields", values=[s.year_before for s in main]), AssistantBars(id="us", name="US average yields", values=[s.us_average for s in main])]))
    w.limits += list(x.limitations[:2])
    w.refer("EIA refinery yields", url="https://www.eia.gov/dnav/pet/pet_pnp_pct_dc_nus_pct_m.htm")
    w.link("Refineries, test of the model", "refineries", params={links.TAB: "calibration"})
    w.suggestions += ["What does a coking refinery make?", "What is the refining margin on the Gulf Coast?", "How accurate are BARREL's forecasts?"]
    return w.done()


def _ledger(w: Writer, repo: Repo) -> Findings:
    """The estimates that BARREL wrote down before each report, and whether anybody changed them since."""
    page = read(repo, *LEDGER)
    x = page.data
    page.quote(w, "check.text", lead=True)
    page.quote(w, "summary")
    for i in (0, 2):
        if i < len(x.rules):
            page.quote(w, f"rules[{i}]")
    if x.records:
        first = x.records[0]
        w.say(f"The newest line was written on {day(first.created_at)}, for the report of {when(first.week, 'W')}.")
        rows = [(i, r) for i, r in enumerate(x.records) if r.counts and "US" in r.target.split(".")][:12] or list(enumerate(x.records))[:12]
        amount = lambda i, r, value, f, cls: AssistantCell(text=with_unit(value, r.estimate.unit, digits=1), value=value, data_class=cls, field=f"records[{i}].{f}") if value is not None else AssistantCell()
        w.table = AssistantTable(title="Estimates in the ledger, newest first", source=page.source(), note="The outcome is the figure that EIA published first. An empty cell means that the report is not out yet.", columns=[
            AssistantColumn(id="name", label="Figure", kind="text"), AssistantColumn(id="week", label="Week ending", kind="date"), AssistantColumn(id="made", label="Written on", kind="date"), AssistantColumn(id="estimate", label="Estimate"),
            AssistantColumn(id="low", label="Low end, 80%"), AssistantColumn(id="high", label="High end, 80%"), AssistantColumn(id="actual", label="Outcome")],
            rows=[AssistantRow(id=str(r.n), cells=[AssistantCell(text=r.name), AssistantCell(text=r.week), AssistantCell(text=r.created_at[:10]), amount(i, r, r.estimate.value, "estimate.value", r.estimate.data_class), amount(i, r, r.low80, "low80", r.estimate.data_class),
                                                   amount(i, r, r.high80, "high80", r.estimate.data_class), amount(i, r, r.actual.value, "actual.value", DataClass.REPORTED) if r.actual else AssistantCell()]) for i, r in rows])
    if x.check.fingerprint:
        w.limits.append("The check compares the ledger with itself. Only a fingerprint that you keep somewhere else can show that somebody rewrote all of it.")
    w.link("Forecasts, record", "forecasts", params={links.TAB: "record"})
    w.suggestions += ["What will the next EIA report show?", "How accurate are the estimates of the next report?", "How accurate are BARREL's forecasts?"]
    return w.done()


def _name(q: AccuracyInputs) -> str:
    return f"{region_text(q.region)} {NOUNS[q.measure]}" if q.measure in OF_REFINERIES else f"{market_text(q.product, q.region)} {NOUNS[q.measure]}"


def _closer(gain: Any) -> str:
    """The gain over a simple rule, in words."""
    return f"{gain.size} {'closer' if gain.value >= 0 else 'further off'}"


#: How the forecasts screen judges a gain over a simple rule.
_JUDGED = ("The gain is unlikely to be luck.", "The gain is small enough to be luck.")


def _luck(verdict: str) -> str:
    """Whether a gain could be luck, as the forecasts screen says it. Its test allows for the number of forecasts, so one p-value on its own does not decide here."""
    return next((f" {text}" for text in _JUDGED if text in verdict), "")


def _share(value: float | None, field: str) -> AssistantCell:
    """A share from 0 to 1, shown as a percentage."""
    return AssistantCell(text=with_unit(value, "share"), value=value, data_class=DataClass.DERIVED, field=field)


def _one_series(w: Writer, repo: Repo, page: Page, q: AccuracyInputs) -> None:
    name, at = _name(q), f"rows[horizon={q.weeks}]"
    x, tenths = page.get(at), 1 if q.measure == "utilization" else None
    fig = lambda label, field, unit: page.figure(w, f"{upper(name)}, {label} {AHEAD[q.weeks]}", f"{at}.{field}", unit, digits=tenths if unit == "points" else None)
    unit = "points" if x.unit == "%" else x.unit
    w.lead(f"{upper(AHEAD[q.weeks])}, BARREL's forecast of {name} has missed by {fig('average miss', 'average_miss', unit)} on average since 2022.")
    if x.is_rule:
        page.quote(w, f"{at}.verdict")                      # says why a simple rule is in use
    else:
        gain = fig("gain over the best simple rule", "gain_pct", "%")
        w.say(f"The best simple rule, {rule_text(x.rule)}, missed by {fig('average miss of the best simple rule', 'rule_miss', unit)}, so the forecast was {_closer(gain)}.{_luck(x.verdict)}")
    if x.cover80 is not None and x.direction is not None:
        w.say(f"The 80% range held the outcome {fig('share of outcomes inside the 80% range', 'cover80', 'share')} of the time. The forecast called rises and falls correctly {fig('share of rises and falls called correctly', 'direction', 'share')} of the time.")
    rows = page.get("rows")
    columns = [AssistantColumn(id="weeks", label="Looking ahead", kind="text"), AssistantColumn(id="average_miss", label="Average miss", unit=unit), AssistantColumn(id="rule_miss", label="Best simple rule", unit=unit),
               AssistantColumn(id="gain_pct", label="Closer by", unit="%", kind="change"), AssistantColumn(id="cover80", label="Inside the 80% range"), AssistantColumn(id="direction", label="Direction right"),
               AssistantColumn(id="n", label="Forecasts tested")]
    number = lambda y, f: AssistantCell(value=getattr(y, f), data_class=DataClass.DERIVED, field=f"rows[horizon={y.horizon}].{f}")
    w.table = AssistantTable(title=f"{upper(name)}, forecasts since 2022", source=page.source(), columns=columns, rows=[AssistantRow(id=str(y.horizon), cells=[
        AssistantCell(text=upper(AHEAD.get(y.horizon, f"{y.horizon} weeks ahead"))), number(y, "average_miss"), number(y, "rule_miss"), number(y, "gain_pct"), _share(y.cover80, f"rows[horizon={y.horizon}].cover80"),
        _share(y.direction, f"rows[horizon={y.horizon}].direction"), number(y, "n")]) for y in rows])
    if h := page.get("history"):
        w.charts.append(AssistantLineChart(title=f"{upper(name)}, reported and forecast {AHEAD[q.weeks]}", unit=h.unit, lines=[h.actual, h.forecast], source=page.source("history"),
                                           bands=[AssistantBand(id="range80", name="80% range", dates=h.low80.dates, low=h.low80.values, high=h.high80.values, data_class=h.low80.data_class)], note="Each forecast stands at the week it was made for."))


def _every_series(w: Writer, repo: Repo, page: Page, q: AccuracyInputs) -> None:
    """All forecasts of one measure: the summary, where they help least, and whether the models still work."""
    if q.product or q.region:
        _some_series(w, page, q)
    else:
        page.quote(w, "summary", lead=True)
    near, far = page.get("by_horizon[0]"), page.get("by_horizon[-1]")
    gain = lambda g: page.figure(w, f"Typical gain over the best simple rule, {g.name}", f"by_horizon[id={g.id}].gain_pct", "%")
    if near.id != far.id:
        w.say(f"The typical forecast was {_closer(gain(near))} than the best simple rule {AHEAD.get(int(near.id), near.name)}, and {_closer(gain(far))} {AHEAD.get(int(far.id), far.name)}.")
    behind = [(i, x) for i, x in enumerate(page.get("rows")) if x.gain_pct <= 0]
    if behind:
        name = lambda x: f"{region_text(x.region)} refinery utilization" if q.measure == "utilization" else f"{market_text(x.product, x.region)} {NOUNS[q.measure]}"
        losses = [page.figure(w, f"{upper(name(x))}, gain over the best simple rule {AHEAD[x.horizon]}", f"rows[{i}].gain_pct", "%") for i, x in behind]
        count = w.count("Forecasts that did no better than a simple rule", losses, "", "Forecasts with no gain over the best simple rule")
        w.say(f"A simple rule did at least as well in {count} {'case' if len(behind) == 1 else 'cases'}: {listed([*(f'{name(x)} {AHEAD[x.horizon]}' for _, x in behind[:4]), *(['others'] if len(behind) > 4 else [])])}.")
    _still_work(w, repo)
    field, what = ("by_region", "Region") if q.product and not q.region else ("by_product", "Product") if q.region else ("by_horizon", "Looking ahead")
    groups = page.get(field)
    label = lambda g: upper(AHEAD.get(int(g.id), g.name)) if field == "by_horizon" else g.name
    columns = [AssistantColumn(id="name", label=what, kind="text"), AssistantColumn(id="forecasts", label="Forecasts"), AssistantColumn(id="better", label="Beat the best simple rule"), AssistantColumn(id="clearly_better", label="By more than luck"),
               AssistantColumn(id="gain_pct", label="Typical gain", unit="%", kind="change"), AssistantColumn(id="cover80", label="Inside the 80% range")]
    number = lambda g, f: AssistantCell(value=getattr(g, f), data_class=DataClass.DERIVED, field=f"{field}[id={g.id}].{f}")
    w.table = AssistantTable(title=f"{page.get('measure_name')}: forecasts since 2022", source=page.source(), columns=columns, rows=[AssistantRow(id=g.id, cells=[
        AssistantCell(text=label(g)), *(number(g, f) for f in ("forecasts", "better", "clearly_better", "gain_pct")), _share(g.cover80, f"{field}[id={g.id}].cover80")]) for g in groups])
    others = page.get("by_product") if len(page.get("by_product")) > 1 else page.get("by_region")
    if len(others) > 1:
        w.charts.append(AssistantBarChart(title="How much closer than the best simple rule", unit="%", categories=[g.name for g in others], horizontal=True, diverging=True, source=page.source("by_product" if len(page.get("by_product")) > 1 else "by_region"),
                                          series=[AssistantBars(id="gain", name="Typical gain", values=[g.gain_pct for g in others])]))


def _some_series(w: Writer, page: Page, q: AccuracyInputs) -> None:
    """The record of one product in every region, or of one region in every product. The summary of the endpoint does not name either."""
    field = f"by_product[id={q.product}]" if q.product else f"by_region[id={q.region}]"
    what = f"{product_text(q.product)} {NOUNS[q.measure]}" if q.product else f"{region_text(q.region)} {NOUNS[q.measure]}"
    if q.measure in OF_REFINERIES:
        what = f"{region_text(q.region)} {NOUNS[q.measure]}" if q.region else NOUNS[q.measure]
    fig = lambda label, name, unit="": page.figure(w, f"{upper(what)}, {label}", f"{field}.{name}", unit)
    w.lead(f"BARREL's weekly forecasts of {what} beat every simple rule in {fig('cases that beat every simple rule', 'better')} of {fig('cases', 'forecasts')} cases since 2022, and in {fig('cases that did so by more than luck', 'clearly_better')} of them by more than luck.")
    w.say(f"A case is {'one region' if q.product else 'one product'} at one distance: one, four, eight or twelve weeks ahead. The 80% range held the outcome {fig('share of outcomes inside the 80% range', 'cover80', 'share')} of the time.")


def _still_work(w: Writer, repo: Repo) -> None:
    """The last check of the models, if there is one and it is up to date."""
    if not offered(*MODELS):
        return
    page = read(repo, *MODELS)
    if page.get("available") and not page.get("outdated") and repo.as_of is None:
        page.quote(w, "summary")


def _one_estimate(w: Writer, repo: Repo, q: AccuracyInputs) -> None:
    """One figure, estimated before each weekly report."""
    page, name = read(repo, *BACKTEST, product=q.product, region=q.region or "US", measure=q.measure, weeks=104), _name(q.model_copy(update={"region": q.region or "US"}))
    if not page.get("available"):
        raise CannotAnswer(page.get("reason"), ASK)
    s, at, tenths = page.get("scores[period=test]"), "scores[period=test]", 1 if q.measure == "utilization" else None
    unit = "points" if page.get("unit") == "%" else page.get("unit")
    fig = lambda label, field, u: page.figure(w, f"{upper(name)}, {label}", field, u, digits=tenths if u == "points" else None)
    w.lead(f"BARREL's estimate of {name} before each report has missed by {fig('average miss before a report', f'{at}.average_miss', unit)} on average since 2022.")
    best = min(page.get("against"), key=lambda x: x.average_miss, default=None)
    if best:
        gain = fig("gain over the best simple rule", f"against[id={best.id}].gain_pct", "%")
        w.say(f"The best simple rule, {rule_text(best.name)}, missed by {fig('average miss of the best simple rule', f'against[id={best.id}].average_miss', unit)}, so the estimate was {_closer(gain)}.{_luck(page.get('verdict'))}")
    w.say(f"The 80% range held EIA's figure {fig('share of reports inside the 80% range', f'{at}.cover80', 'share')} of the time. The estimate called rises and falls correctly {fig('share of rises and falls called correctly', f'{at}.right_way', 'share')} of the time.")
    number = lambda x, f: AssistantCell(value=getattr(x, f), data_class=DataClass.DERIVED, field=f"against[id={x.id}].{f}")
    w.table = AssistantTable(title=f"{upper(name)}: the estimate against simple rules since 2022", source=page.source(), rows=[AssistantRow(id=x.id, cells=[AssistantCell(text=x.name), number(x, "average_miss"), number(x, "gain_pct")]) for x in page.get("against")],
                             columns=[AssistantColumn(id="rule", label="Simple rule", kind="text"), AssistantColumn(id="average_miss", label="Average miss", unit=unit), AssistantColumn(id="gain_pct", label="BARREL was closer by", unit="%", kind="change")])
    actual, estimate, low, high = (page.get(x) for x in ("actual", "estimate", "low80", "high80"))
    if actual and estimate:
        w.charts.append(AssistantLineChart(title=f"{upper(name)}, reported and estimated before the report", unit=page.get("unit"), lines=[actual, estimate], source=page.source("estimate"),
                                           bands=[AssistantBand(id="range80", name="80% range", dates=low.dates, low=low.values, high=high.values, data_class=low.data_class)] if low and high else []))
    w.limits.append(page.get("note"))


def _every_estimate(w: Writer, repo: Repo, q: AccuracyInputs) -> None:
    """The five US figures that traders look for first, and how the last report compared with its estimates."""
    page = read(repo, *REPORT)
    if not page.get("available"):
        raise CannotAnswer(page.get("reason"), ASK)
    rows = [(i, x) for i, x in enumerate(page.get("rows")) if x.headline and x.average_miss is not None]
    page.quote(w, "last_text", lead=True)
    name = lambda x: f"{region_text(x.region)} refinery utilization" if x.measure == "utilization" else f"{market_text(x.product, x.region)} stocks"
    miss = {x.key: page.figure(w, f"{name(x)}, average miss before a report", f"rows[key={x.key}].average_miss", "points" if x.unit == "%" else x.unit, digits=1 if x.unit == "%" else None) for _, x in rows}
    w.say(f"Since 2022, the estimates before each report have missed by this much on average: {listed([f'{name(x)} by {miss[x.key]}' for _, x in rows])}.")
    _still_work(w, repo)
    columns = [AssistantColumn(id="name", label="Figure", kind="text"), AssistantColumn(id="average_miss", label="Average miss"), AssistantColumn(id="last", label="Last estimate"), AssistantColumn(id="actual", label="EIA reported"), AssistantColumn(id="error", label="Miss", kind="change")]
    at = lambda x, f, value, cls: AssistantCell(value=value, data_class=cls, field=f"rows[key={x.key}].{f}") if value is not None else AssistantCell()
    w.table = AssistantTable(title=f"The estimates for {when(page.get('last_week'), 'W')}" if page.get("last_week") else "The last estimates", source=page.source(), columns=columns, rows=[AssistantRow(id=x.key, cells=[
        AssistantCell(text=f"{name(x)}, {x.unit}"), at(x, "average_miss", x.average_miss, DataClass.DERIVED), *([
            at(x, "last.estimate", x.last.estimate, DataClass.ESTIMATED), AssistantCell(value=x.last.actual.value, data_class=x.last.actual.data_class, ref=x.last.actual.ref) if x.last.actual.ref else at(x, "last.actual.value", x.last.actual.value, x.last.actual.data_class),
            at(x, "last.error", x.last.error, DataClass.DERIVED)] if x.last else [AssistantCell()] * 3)]) for _, x in rows])
    w.limits.append(page.get("limitations[0]"))


# ---------------------------------------------------------------------------
# The checks on the data, and what EIA changed
# ---------------------------------------------------------------------------
class CheckInputs(Inputs):
    show: Literal["checks", "revisions", "weekly"] = "checks"
    product: CoreProduct | None = None                  # these three are for the weekly report against the monthly one
    region: MainRegion | None = None
    measure: Literal[tuple(BOTH_WAYS)] | None = None                            # type: ignore[valid-type]


def fill_checks(d: Draft) -> None:
    r = d.r
    if r.has("weekly_monthly") or r.has("accurate") and r.has("weekly"):
        d.put("show", "weekly")
        d.product(default="GASOLINE", what="The comparison of weekly and monthly figures")
        d.region(MAIN_REGIONS, default="US", what="The comparison of weekly and monthly figures")
        if said := next(({"field_production": "production"}.get(m, m) for m in r.measures if m in {*BOTH_WAYS, "field_production"}), None):
            d.put("measure", said)
        return
    d.put("show", "revisions" if r.has("revised") else "checks")


def checks(repo: Repo, q: CheckInputs) -> Findings:
    w = Writer(repo)
    if q.show == "weekly":
        _weekly(w, repo, q)
        w.suggestions += ["What did EIA revise?", "How accurate are BARREL's forecasts?", "What does product supplied mean?"]
        return w.done()
    (_revisions if q.show == "revisions" else _checks)(w, repo)
    w.link("Data", "data", params={links.TAB: q.show})
    w.suggestions += ["What did EIA revise?" if q.show == "checks" else "How far are weekly figures from the monthly ones?", "When is the next EIA report?", "How accurate are BARREL's forecasts?"]
    return w.done()


def _counted(w: Writer, page: Page, label: str, field: str, count: int, text: str) -> Any:
    """How many items a list of the response has."""
    return w.figure(label, count, "", DataClass.DERIVED, source=page.source(field), working=AssistantWorking(rule="count", text=text, of=[]))


def _weekly(w: Writer, repo: Repo, q: CheckInputs) -> None:
    """How far EIA's weekly figures were from the monthly ones that followed."""
    page = read(repo, *WEEKLY, product=q.product)
    every = [(i, x) for i, x in enumerate(page.get("rows")) if x.region == q.region]
    rows = [r for r in every if r[1].product == q.product] + [r for r in every if r[1].product != q.product]           # EIA splits gasoline: demand and output are those of finished gasoline
    order = [q.measure] if q.measure else ["demand", "runs", "stocks"]                       # demand is the line that people doubt first
    main = next(((i, x, BOTH_WAYS[m][1]) for m in order for i, x in rows if x.component in BOTH_WAYS[m][0] and x.product != "GASOLINE_BC"), None)
    if main is None:
        raise CannotAnswer(f"EIA does not publish that line for {place_text(q.region)} both every week and every month, so there is nothing to compare.", ["How far are weekly figures from the monthly ones?"])
    i, x, noun = main
    name = f"{region_text(q.region)} {noun}" if noun in {"crude runs", "refinery utilization"} else f"{market_text(x.product, q.region)} {noun}"
    unit = "points" if x.unit == "%" else x.unit
    fig = lambda label, field, u, period=page.get("until"): page.figure(w, f"{upper(name)}, {label}", f"rows[{i}].{field}", u, DataClass.DERIVED, period=period, freq="M")
    gap = fig("average gap between the weekly and the monthly figure", "typical", unit)
    share = f" ({fig('the same gap in percent of the monthly figure', 'typical_pct', '%')})" if x.typical_pct is not None else ""
    w.lead(f"Since {pd.Timestamp(page.get('since')):%B %Y}, EIA's weekly figure for {name} has been {gap}{share} away from the monthly one on average.")
    lean, largest = fig("average difference, weekly minus monthly", "lean", unit), fig("largest difference, weekly minus monthly", "largest", unit, x.largest_period)
    w.say("The misses went both ways, so on average they cancel." if is_nil(lean) else f"On average the weekly figure was {lean.size} too {'high' if lean.value > 0 else 'low'}.")
    w.say(f"The largest gap was in {pd.Timestamp(x.largest_period):%B %Y}, when the weekly figure was {largest.size} too {'high' if largest.value > 0 else 'low'}.")
    w.say("The weekly report rests on a sample of companies. The monthly one comes about two months later, covers all of them, and replaces the weekly estimate.")
    page.quote(w, "method")
    cell = lambda n, y, f, u=None: AssistantCell(value=getattr(y, f), data_class=DataClass.DERIVED, field=f"rows[{n}].{f}", text=u) if getattr(y, f) is not None else AssistantCell()
    w.table = AssistantTable(title=f"Weekly against monthly figures: {market_text(q.product, q.region)}", source=page.source(), columns=[
        AssistantColumn(id="line", label="Line", kind="text"), AssistantColumn(id="unit", label="Unit", kind="text"), AssistantColumn(id="typical", label="Average gap"), AssistantColumn(id="typical_pct", label="Average gap", unit="%"),
        AssistantColumn(id="lean", label="Weekly minus monthly", kind="change"), AssistantColumn(id="largest", label="Largest gap", kind="change"), AssistantColumn(id="month", label="In the month to", kind="date")],
        rows=[AssistantRow(id=f"{y.product}.{y.component}.{y.region}", cells=[AssistantCell(text=y.component_name if y.product == q.product else f"{y.component_name}, {product_text(y.product)}"), AssistantCell(text="points" if y.unit == "%" else y.unit), cell(n, y, "typical"), cell(n, y, "typical_pct"), cell(n, y, "lean"), cell(n, y, "largest"),
                                                                               AssistantCell(text=y.largest_period)]) for n, y in rows])
    line = lambda id, label, cls: Line(id=id, name=label, unit=x.unit, data_class=cls, dates=x.periods, values=getattr(x, id))
    w.charts.append(AssistantLineChart(title=f"{upper(name)}: the weekly report and the monthly one", unit=x.unit, source=page.source(f"rows[{i}]"), lines=[line("weekly", "What the weekly reports said", DataClass.DERIVED), line("monthly", "Monthly report", DataClass.REPORTED)]))
    w.link("Data, revisions", "data", product=q.product, region=q.region, params={links.TAB: "revisions", links.LINE: f"{x.product}.{x.component}.{x.region}"})


def _checks(w: Writer, repo: Repo) -> None:
    page = read(repo, *CHECKS)
    found = page.get("checks")
    if not found:
        raise CannotAnswer("This dataset has no record of its checks.", ["Did all the data checks pass?"])
    failed = [(i, c) for i, c in enumerate(found) if not c.ok]
    every = _counted(w, page, "Checks on this dataset", "checks", len(found), "Every check in the list")
    if not failed:
        w.lead(f"All {every} checks on this dataset passed.")
    else:
        names = listed([f'"{c.name}"' for _, c in failed[:3]])
        w.lead(f"{upper(_words(len(failed)))} of the {every} checks on this dataset did not pass: {names}.")
        for i, c in failed[:3]:
            page.quote(w, f"checks[{i}].detail")
        if not any(c.critical for _, c in failed):
            w.say("BARREL marks no failed check as critical, so it uses the dataset." if len(failed) > 1 else "BARREL does not mark that check as critical, so it uses the dataset.")
    if newer := page.get("rejected"):
        why = listed([f'"{c.name}"' for c in newer.failed[:3]])
        w.say(f"BARREL refused a newer build of the data{f', made on {day(newer.built_at)}' if newer.built_at else ''}{f', because this check failed: {why}' if why else ''}. The data in use is the build before it.")
    for i in range(min(3, len(page.get("warnings")))):
        page.quote(w, f"warnings[{i}]")
    if gaps := page.get("largest_gaps"):
        g = gaps[0]
        size = w.figure(f"{upper(market_text(g.product, g.region))}, gap in the balance", g.residual_kbd, "kb/d", DataClass.DERIVED, period=g.period, freq="M", source=page.source("largest_gaps[0].residual_kbd"))
        w.say(f"The monthly balance with the largest gap is {market_text(g.product, g.region)} in {when(g.period, 'M')}: supply and disposition differ by {size.size}.")
    order = [*failed, *((i, c) for i, c in enumerate(found) if c.ok)]
    w.table = AssistantTable(title="Checks on this dataset", source=page.source("checks"), columns=[AssistantColumn(id="name", label="Check", kind="text"), AssistantColumn(id="ok", label="Result", kind="text"), AssistantColumn(id="detail", label="Detail", kind="text")],
                             rows=[AssistantRow(id=str(i), cells=[AssistantCell(text=upper(c.name)), AssistantCell(text="passed" if c.ok else "did not pass"), AssistantCell(text=c.detail)]) for i, c in order])


def _words(n: int) -> str:
    return {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine"}.get(n, "several")


def _revisions(w: Writer, repo: Repo) -> None:
    page = read(repo, *REVISIONS)
    copies = page.get("copies")
    if len(copies) < 2:
        w.lead("BARREL cannot show a revision yet, because it needs two copies of EIA's weekly data to compare.")
        page.quote(w, "message")
        return
    changed, compared = page.figure(w, "Weekly figures that changed", "changed"), page.figure(w, "Weekly figures compared", "compared")
    w.lead(f"EIA changed {changed} of the {compared} weekly figures that BARREL compared.")
    w.say(f"BARREL compared the copies of {day(copies[-2].seen_at)} and {day(copies[-1].seen_at)}.")
    page.quote(w, "message")
    name = lambda key: info.source_name if (info := repo.info(key)) else key
    rows = page.get("rows")[:20]
    if rows:
        columns = [AssistantColumn(id="name", label="Figure", kind="text"), AssistantColumn(id="period", label="Week ending", kind="date"), AssistantColumn(id="unit", label="Unit", kind="text"), AssistantColumn(id="before", label="Before"),
                   AssistantColumn(id="after", label="After"), AssistantColumn(id="difference", label="Change", kind="change")]
        number = lambda i, x, f, cls: AssistantCell(value=getattr(x, f), data_class=cls, field=f"rows[{i}].{f}")
        w.table = AssistantTable(title="The largest revisions", source=page.source(), columns=columns, rows=[AssistantRow(id=f"{x.key}@{x.period}", cells=[
            AssistantCell(text=name(x.key)), AssistantCell(text=x.period), AssistantCell(text=x.unit), number(i, x, "before", DataClass.REPORTED), number(i, x, "after", DataClass.REPORTED), number(i, x, "difference", DataClass.DERIVED)]) for i, x in enumerate(rows)])


# ---------------------------------------------------------------------------
def _trained() -> str:
    """Changes with a new model, a new check of the models, and a new line in the ledger."""
    from ..config import get_settings
    from ..forecasting import ledger, monitoring, nowcast
    from ..forecasting.registry import Registry

    files = [monitoring.saved_at(), *(ledger.Ledger().folder / f"{name}.jsonl" for name in ledger.FILES), *sorted((get_settings().models_dir / "refining").glob("*"))]
    return str((Registry().stamp(), Registry(nowcast.KIND).stamp(), [f.stat().st_mtime_ns if f.exists() else 0 for f in files]))


def _copies() -> str:
    """Changes when a refresh adds a copy of the weekly data."""
    from ..config import get_settings

    return str(sorted(f.name for f in get_settings().vintages_dir.glob("*")))


def _ready(*parts: tuple[str, str]) -> Any:
    return lambda: None if all(offered(*p) for p in parts) else "The record behind this answer is not available."


TOOLS = (
    Tool("accuracy", "Check the record of the forecasts", "How far BARREL's forecasts and estimates have missed since 2022, against simple rules and against their own ranges.", "history", AccuracyInputs, fill_accuracy, accuracy,
         needs=("barrel.forecasting.weekly", "barrel.forecasting.nowcast"), ready=_ready(RECORD, BACKTEST, REPORT), stamp=_trained,
         examples=("How accurate are BARREL's forecasts?", "How accurate are the forecasts of East Coast distillate stocks?", "Show me the forecast ledger.", "How good is the refinery model?")),
    Tool("data_checks", "Show the checks on the data", "Whether the dataset passed its checks, what EIA has changed since the copy before, and how far weekly figures are from monthly ones.", "source", CheckInputs, fill_checks, checks,
         ready=_ready(CHECKS, REVISIONS), stamp=_copies, examples=("Did all the data checks pass?", "What did EIA revise?", "How far are weekly figures from the monthly ones?")),
)
