"""The next weekly report: what BARREL expects it to show, and how the last estimate turned out."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Literal

from ..core.taxonomy import DataClass
from ..store.repo import Repo
from . import links
from .answer import (AssistantBarChart, AssistantBars, AssistantCell, AssistantColumn, AssistantRow, AssistantTable, CannotAnswer, Findings, Shown, Writer, day, listed, place_text, region_text, upper, when)
from .endpoints import Page, offered, read
from .phrases import at_place, is_nil
from .tool import MAIN_REGIONS, CoreProduct, Draft, Inputs, MainRegion, Tool
from .tracks import find

ROUTER, PATH = "nowcast", "/nowcast"
#: What the report covers and BARREL estimates, for each measure a question can name.
ESTIMATED = {"stocks": "stocks", "stock_change": "stocks", "utilization": "utilization", "runs": "utilization"}


class NextReportInputs(Inputs):
    product: CoreProduct | None = None                      # none means every figure for the region
    region: MainRegion = "US"
    measure: Literal["stocks", "utilization"] = "stocks"
    asked: Literal["down", "up"] | None = None              # "will stocks draw?"
    week: date | None = None                                # the week that a report covers. None means the next report
    look_for: Literal["estimate", "chance", "drivers"] = "estimate"


def fill_next_report(d: Draft) -> None:
    r = d.r
    said = next((m for m in r.measures), None)
    if said and said not in ESTIMATED:
        raise CannotAnswer("Before a report, BARREL estimates stocks and refinery utilization only.", ["What will the next EIA report show?", "Will US distillate stocks rise in the next report?"])
    d.put("measure", ESTIMATED.get(said or "", "stocks"), "question" if said else "default")
    if d.values["measure"] == "utilization":
        d.put("product", "CRUDE")
    else:
        d.product(optional=True, what="The estimate")
        if r.direction and "product" not in d.values and not r.regions:
            d.product(what="The estimate")                  # "will stocks draw?" needs one line
    if r.regions:
        d.region(MAIN_REGIONS, what="The estimate")
    else:
        d.put("region", "US", "default")
    if r.direction:
        d.put("asked", r.direction)
    _which_report(d)
    if "product" in d.values and "week" not in d.values and (r.has("chance") or r.has("why") or r.has("estimate") and r.has("change")):
        d.put("look_for", "chance" if r.has("chance") else "drivers")


WEEK = timedelta(days=7)


def _which_report(d: Draft) -> None:
    """A date in the question picks the report for the week it is in. EIA's weeks end on a Friday."""
    p, latest = d.r.period, d.repo.latest_period("W").date()
    if p is not None and p.kind in {"day", "week"}:
        week = p.end + timedelta(days=(4 - p.end.weekday()) % 7)
        if week > latest + WEEK:
            raise CannotAnswer(f"Before a report, BARREL estimates only the next one, for the week ending {day(latest + WEEK)}. For later weeks it has forecasts.", ["Where will East Coast distillate stocks be in four weeks?", "What will the next EIA report show?"])
        d.put("week", week)
        if week != p.end:
            d.assume(f"{day(p.end)} is in the week ending {day(week)}.")
    elif d.r.has("nowcast", "estimate") and d.r.has("last_week", "previous_week"):
        d.put("week", latest - WEEK if d.r.has("previous_week") else latest)


def next_report(repo: Repo, q: NextReportInputs) -> Findings:
    before = q.week - WEEK if q.week and q.week <= repo.latest_period("W").date() else None              # an earlier report, by the week before it
    page = read(repo, ROUTER, PATH, at=before)
    if not page.get("available"):
        raise CannotAnswer(page.get("reason"), ["Where will East Coast distillate stocks be in four weeks?", "When is the next EIA report?"])
    w = Writer(repo)
    if before:
        (_one_past if q.product else _all_past)(w, repo, page, q)
    elif q.product:
        _one(w, repo, page, q)
    else:
        _all(w, repo, page, q)
    page.quote(w, "status_text")
    w.limits += [page.get("basis"), page.get("limitations[0]")]
    w.link("Forecasts", "forecasts", product=q.product, region=q.region, at=before, freq="W" if before else None, params={links.MEASURE: "utilization" if q.measure == "utilization" else ""})
    w.suggestions += ["What will the next EIA report show?"] if q.product else ["Will US distillate stocks rise in the next report?"]
    w.suggestions += ["Where will East Coast distillate stocks be in four weeks?", "When is the next EIA report?"]
    return w.done()


def _row(repo: Repo, page: Page, q: NextReportInputs) -> tuple[str, Any, str]:
    """Where the figure is in the response, its row, and its name in a sentence."""
    field = f"rows[measure={q.measure},product={q.product},region={q.region}]"
    try:
        x = page.get(field)
    except LookupError as e:
        raise CannotAnswer(f"BARREL does not estimate that figure for {place_text(q.region)}.", ["What will the next EIA report show?"]) from e
    if x.estimate is None:
        raise CannotAnswer("EIA left this figure out of the report before, so there was nothing to start from.", ["What will the next EIA report show?"])
    return field, x, f"{region_text(q.region)} refinery utilization" if q.measure == "utilization" else find(repo, q.product, q.region, "stocks", "W").name


def _one(w: Writer, repo: Repo, page: Page, q: NextReportInputs) -> None:
    field, x, name = _row(repo, page, q)
    pair, unit = ("they", "land") if q.measure == "stocks" else ("it", "lands"), "points" if x.unit == "%" else x.unit
    week, tenths = page.get("week"), 1 if x.unit == "%" else None

    def fig(label: str, path: str, cls: DataClass = DataClass.FORECAST, u: str = "") -> Shown:
        return page.figure(w, f"{upper(name)}, {label}", f"{field}.{path}", u or x.unit, cls, period=week, freq="W", digits=None if u else tenths)

    value, before, change = fig("estimate", "estimate"), page.figure(w, upper(name), f"{field}.previous", freq="W", digits=tenths), fig("estimated change", "change", u=unit)
    chance = q.look_for == "chance" and x.confidence and x.chance_up is not None
    if chance:
        words = {True: ("build", "draw"), False: ("rise", "fall")}[q.measure == "stocks"]
        likelier, asked = x.chance_up >= 0.5, q.asked == "up" if q.asked else x.chance_up >= 0.5
        sure = page.figure(w, f"{upper(name)}, chance of a {words[not likelier]}", f"{field}.confidence.sure", "share", DataClass.FORECAST, period=week, freq="W")
        w.lead(f"BARREL {'puts' if likelier == asked else 'leans the other way: it puts'} the chance of a {words[not likelier]} in {name} at {sure} for {when(week, 'W')}.")
        w.say(f"When it was about this sure before, it got the direction right {page.figure(w, 'Share of such calls that came true since 2022', f'{field}.confidence.right', 'share', DataClass.DERIVED)} of the time since 2022.")
    if chance:
        w.say(f"Its estimate is {value}, against {before} in the last report.")
    elif x.movement == "little change" or is_nil(change):
        w.lead(f"BARREL expects little change in {name}: {value} in {when(week, 'W')}, against {before} in the last report.")
    else:
        start = f"BARREL {'expects' if q.asked is None or (change.value > 0) == (q.asked == 'up') else f'does not expect a ' + ('rise' if q.asked == 'up' else 'fall') + '. It expects'}"
        w.lead(f"{start} {name} to {'rise' if change.value > 0 else 'fall'} {change.size} to {value} in {when(week, 'W')}.")
    drivers = sorted((i for i, y in enumerate(x.drivers) if y.effect), key=lambda i: -abs(x.drivers[i].effect))[:8]
    if q.look_for == "drivers" and drivers:
        effect = lambda y: page.figure(w, f"{upper(name)}, effect of {y.name[0].lower()}{y.name[1:]}", f"{field}.drivers[id={y.id}].effect", unit, DataClass.FORECAST, period=week, freq="W", digits=tenths)
        w.say("What moves the estimate most: " + listed([f"{y.name[0].lower()}{y.name[1:]} ({effect(y).signed})" for y in [x.drivers[i] for i in drivers if not x.drivers[i].name.lower().startswith("all other")][:3]]) + ".")
    w.say(f"There is an 80% chance that {pair[0]} {pair[1]} between {fig('low end of the 80% range', 'low80').bare} and {fig('high end of the 80% range', 'high80')}.")
    if x.confidence and not chance:
        page.quote(w, f"{field}.confidence.text")
    page.quote(w, f"{field}.verdict")
    if x.last and x.last.actual.value is not None:
        w.say(f"For {when(x.last.week, 'W')}, the estimate was {page.figure(w, f'{upper(name)}, last estimate', f'{field}.last.estimate', x.unit, DataClass.ESTIMATED, period=x.last.week, freq='W', digits=tenths)} and EIA reported "
              f"{page.figure(w, upper(name), f'{field}.last.actual', freq='W', digits=tenths)}.")
        page.quote(w, f"{field}.last.text")
    if drivers:
        w.charts.append(AssistantBarChart(title=f"{upper(name)}: what moves the estimate", unit=unit, categories=[x.drivers[i].name for i in drivers], horizontal=True, diverging=True,
                                          series=[AssistantBars(id="effect", name="Effect on the estimate", values=[x.drivers[i].effect for i in drivers])], source=page.source(f"{field}.drivers"),
                                          note="The effects of all inputs add up to the estimated change." if len(drivers) == len(x.drivers) else "The chart shows the largest effects."))
    _table(w, page, [x])


def _one_past(w: Writer, repo: Repo, page: Page, q: NextReportInputs) -> None:
    """The estimate for an earlier report, and what EIA then published."""
    field, x, name = _row(repo, page, q)
    rate = x.unit == "%"
    week, unit, tenths = page.get("week"), "points" if rate else x.unit, 1 if rate else None
    fig = lambda label, path, u="", cls=DataClass.ESTIMATED: page.figure(w, f"{upper(name)}, {label}", f"{field}.{path}", u or x.unit, cls, period=week, freq="W", digits=tenths)
    value, low, high = fig("estimate before the report", "estimate"), fig("low end of the 80% range", "low80"), fig("high end of the 80% range", "high80")
    if x.actual is None or x.actual.value is None:
        w.lead(f"BARREL's estimate of {name} for {when(week, 'W')} was {value}. EIA left this figure out of the report.")
        return
    actual, miss = page.figure(w, upper(name), f"{field}.actual", freq="W", digits=tenths), fig("estimate minus the published figure", "error", unit, DataClass.DERIVED)
    w.lead(f"BARREL's estimate of {name} for {when(week, 'W')} was {value}, and EIA reported {actual}. " + ("The estimate was right." if is_nil(miss) else f"The estimate was {miss.size} too {'high' if miss.value > 0 else 'low'}."))
    if x.previous and x.previous.value is not None:
        before = page.figure(w, upper(name), f"{field}.previous", freq="W", digits=tenths)
        expected, came = fig("estimated change", "change", unit), w.work(f"{upper(name)}, change on the week", "difference", [actual, before], unit, "The figure in the report minus the one before it")
        moved = lambda c: "no change" if is_nil(c) else f"a {'rise' if c.value > 0 else 'fall'} of {c.size}"
        w.say(f"BARREL expected {moved(expected)} from the report before. EIA reported {moved(came)}.")
    if x.inside80 is not None:
        w.say(f"The 80% range ran from {low.bare} to {high}, so EIA's figure was {'inside' if x.inside80 else 'outside'} it.")
    page.quote(w, f"{field}.verdict")
    _past_table(w, page, [x])


def _all_past(w: Writer, repo: Repo, page: Page, q: NextReportInputs) -> None:
    """Every estimate for an earlier report beside the published figures."""
    rows = [x for x in page.get("rows") if (x.headline if q.region == "US" else x.region == q.region) and x.estimate is not None]
    judged = [x for x in page.get("rows") if x.inside80 is not None]
    published = lambda x: page.figure(w, x.name, f"rows[key={x.key}].actual", freq="W", digits=1 if x.unit == "%" else None)
    held, of = (w.count(label, [published(x) for x in some], "", "Figures in this report") for label, some in (("Figures inside the 80% range", [x for x in judged if x.inside80]), ("Figures with an estimate", judged)))
    w.lead(f"In the report for {when(page.get('week'), 'W')}, {held} of {of} figures were inside BARREL's 80% range.")
    page.quote(w, "summary")
    _past_table(w, page, rows)


def _past_table(w: Writer, page: Page, rows: list[Any]) -> None:
    units, at = {x.unit for x in rows}, lambda x, f, value, cls: AssistantCell(value=value, data_class=cls, field=f"rows[key={x.key}].{f}") if value is not None else AssistantCell()
    columns = [AssistantColumn(id="name", label="Figure", kind="text"), AssistantColumn(id="unit", label="Unit", kind="text"), AssistantColumn(id="estimate", label="Estimate"), AssistantColumn(id="low80", label="80% range, low"),
               AssistantColumn(id="high80", label="80% range, high"), AssistantColumn(id="actual", label="EIA reported"), AssistantColumn(id="error", label="Miss", kind="change")]
    w.table = AssistantTable(title=f"The estimates for {when(page.get('week'), 'W')}", source=page.source(), columns=[c for c in columns if c.id != "unit" or len(units) > 1], note="A miss above zero means that the estimate was too high.", rows=[
        AssistantRow(id=x.key, cells=[AssistantCell(text=x.name), *([AssistantCell(text=x.unit)] if len(units) > 1 else []), at(x, "estimate.value", x.estimate.value, x.estimate.data_class), at(x, "low80", x.low80, x.estimate.data_class),
                                      at(x, "high80", x.high80, x.estimate.data_class), AssistantCell(value=x.actual.value, data_class=x.actual.data_class, ref=x.actual.ref) if x.actual else AssistantCell(), at(x, "error", x.error, DataClass.DERIVED)]) for x in rows])


def _all(w: Writer, repo: Repo, page: Page, q: NextReportInputs) -> None:
    rows = [x for x in page.get("rows") if (x.headline if q.region == "US" else x.region == q.region) and x.estimate is not None]
    if q.region == "US":
        page.quote(w, "summary", lead=True)
    else:
        parts = []
        for x in rows:
            if x.measure != "stocks":
                continue
            change = page.figure(w, f"{x.name}, estimated change", f"rows[key={x.key}].change", x.unit, DataClass.FORECAST, period=page.get("week"), freq="W")
            fuel = {"CRUDE": "crude", "JET": "jet fuel"}.get(x.product, x.product.lower())
            parts.append(f"{fuel} little changed" if x.movement == "little change" or is_nil(change) else f"{fuel} {'up' if change.value > 0 else 'down'} {change.size}")
        w.lead(f"For {when(page.get('week'), 'W')}, BARREL expects stocks {at_place(q.region)} to show {listed(parts)}.")
    page.quote(w, "last_text")
    _table(w, page, rows)


def _table(w: Writer, page: Page, rows: list[Any]) -> None:
    units = {x.unit for x in rows}
    columns = [AssistantColumn(id="name", label="Figure", kind="text"), AssistantColumn(id="unit", label="Unit", kind="text"), AssistantColumn(id="previous", label="Last report"), AssistantColumn(id="estimate", label="Estimate"),
               AssistantColumn(id="change", label="Change", kind="change"), AssistantColumn(id="low80", label="80% range, low"), AssistantColumn(id="high80", label="80% range, high"), AssistantColumn(id="average_miss", label="Average miss since 2022")]
    number = lambda x, f, cls: AssistantCell(value=getattr(x, f), data_class=cls, field=f"rows[key={x.key}].{f}")
    w.table = AssistantTable(title="Estimates for the next report", source=page.source(), columns=[c for c in columns if c.id != "unit" or len(units) > 1], rows=[
        AssistantRow(id=x.key, cells=[AssistantCell(text=x.name), *([AssistantCell(text=x.unit)] if len(units) > 1 else []),
                                      AssistantCell(value=x.previous.value, data_class=x.previous.data_class, ref=x.previous.ref) if x.previous else AssistantCell(),
                                      AssistantCell(value=x.estimate.value, data_class=x.estimate.data_class, field=f"rows[key={x.key}].estimate.value"), number(x, "change", x.estimate.data_class),
                                      number(x, "low80", x.estimate.data_class), number(x, "high80", x.estimate.data_class), number(x, "average_miss", DataClass.DERIVED)]) for x in rows])


def _stamp() -> str:
    """The estimate changes with a new model, a new line in the ledger, and the clock."""
    from ..forecasting import ledger, nowcast
    from ..forecasting.registry import Registry

    lines = [(ledger.Ledger().folder / f"{name}.jsonl") for name in ledger.FILES]
    return str((Registry(nowcast.KIND).stamp(), [f.stat().st_mtime_ns if f.exists() else 0 for f in lines], f"{datetime.now():%Y-%m-%d %H:%M}"))


TOOLS = (
    Tool("next_report", "Estimate the next weekly report", "What BARREL expects the next EIA weekly report to show, before it comes out, with ranges and its record so far.", "query", NextReportInputs, fill_next_report, next_report,
         needs=("barrel.forecasting.nowcast",), ready=lambda: None if offered(ROUTER, PATH) else "The estimate of the next report is not available.", stamp=_stamp,
         examples=("What will the next EIA report show?", "Will US distillate stocks rise in the next report?", "What was your estimate of US gasoline stocks for last week?")),
)
