"""Tools about market conditions: tightness, alerts, regimes, similar periods, prices and forecasts.

Each one reads the endpoint that owns the subject, so the numbers match the screens.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta
from typing import Annotated, Any, Literal

import pandas as pd
from pydantic import AfterValidator, Field

from ..config import get_settings
from ..core.taxonomy import CORE_PRODUCTS, DataClass
from ..store.edition import left_out
from ..store.repo import Repo
from . import links
from .answer import (AssistantBand, AssistantBarChart, AssistantBars, AssistantCell, AssistantColumn, AssistantFan, AssistantFanChart, AssistantLineChart, AssistantRow, AssistantTable,
                     AssistantWorking, CannotAnswer, Findings, Shown, Writer, day, in_place, listed, market_text, place_text, product_text, region_text, upper, when)
from .endpoints import Page, offered, read
from .phrases import both_moves, is_nil, main_region, rose
from .reader import back_to, coming
from .tool import MAIN_REGIONS, PART_OF, Context, CoreProduct, Draft, Inputs, MainRegion, Tool, not_yet_published
from .tools_lines import cell

#: Questions about prices that the public edition can answer, with EIA's averages for the whole country.
PUBLIC_QUESTIONS = ("What is the wholesale price of diesel?", "What is the 3-2-1 crack?", "What is the US retail gasoline price?", "What is the refining margin on the Gulf Coast?")
STOCK_REGIONS = ("US", "P1", "P1A", "P1B", "P1C", "P2", "P3", "P4", "P5")
StockRegion = Literal[STOCK_REGIONS]                    # type: ignore[valid-type]


def _ready(router: str, path: str, what: str):
    return lambda: None if offered(router, path) else f"The {what} part of BARREL is not available."


def _priced(path: str, rule: str = "spot_prices"):
    """For a tool that needs spot prices. The public edition has none, and nothing can stand in for these answers."""
    ready = _ready("prices", path, "prices")
    return lambda: str(left_out(rule)) if get_settings().public else ready()


def _num(value: float | None, field: str, cls: DataClass | str = DataClass.DERIVED) -> AssistantCell:
    return AssistantCell(value=value, data_class=None if value is None else DataClass(cls), field=field)


# ---------------------------------------------------------------------------
# Tightness
# ---------------------------------------------------------------------------
class TightnessInputs(Inputs):
    product: CoreProduct | None = None          # none means every product
    region: StockRegion | None = None           # none means every region
    side: Literal["tight", "loose"] = "tight"
    at: date | None = None
    than: StockRegion | None = None             # a second market, for "is the East Coast tighter than the Gulf Coast"
    than_product: CoreProduct | None = None


def fill_tightness(d: Draft) -> None:
    r = d.r
    ranking = r.has("which", "rank", "all_regions", "all_products")
    if r.weighs and not ranking:                # the second market of "tighter than" and "or". "And" asks for both, and the answer says that it leaves one out
        others = [x for x in r.regions[1:2] if x in STOCK_REGIONS]
        fuels = [x for p in r.products[1:2] if (x := PART_OF.get(p, p)) in CORE_PRODUCTS]
        if others:
            d.put("than", others[0])
        elif fuels:
            d.put("than_product", fuels[0])
    d.product(optional=ranking, what="The tightness score")
    d.region(STOCK_REGIONS, optional=ranking, what="The tightness score")
    if d.r.has("loose"):
        d.put("side", "loose")
    d.at("W")


def tightness(repo: Repo, q: TightnessInputs) -> Findings:
    return _tight_market(repo, q) if q.product and q.region and not (q.than or q.than_product) else _tight_board(repo, q)


def _tight_board(repo: Repo, q: TightnessInputs) -> Findings:
    w, page = Writer(repo), read(repo, "signals", "/signals/tightness/board", at=q.at)
    pair = [(q.product, q.region), (q.than_product or q.product, q.than or q.region)] if q.product and q.region else []
    cells = [c for c in page.get("cells") if c.score is not None and ((c.product, c.region) in pair if pair else q.product in (None, c.product) and q.region in (None, c.region))]
    if missing := [x for x in pair if x not in {(c.product, c.region) for c in cells}]:
        raise CannotAnswer(f"There is no tightness score for {market_text(*missing[0])}.", ["Which markets are tightest?"])
    if not cells:
        raise CannotAnswer("There is no tightness score for that choice.", ["Which markets are tightest?"])
    cells.sort(key=lambda c: c.score if q.side == "loose" else -c.score)
    path = lambda c: f"cells[product={c.product},region={c.region}]"
    score = lambda c: page.figure(w, f"{market_text(c.product, c.region)}, tightness score", f"{path(c)}.score", "score", period=page.get("at"), freq="W")
    first = cells[0]
    late = not_yet_published(repo, "W", q.at)
    if len(pair) == 2 and len(cells) == 2:
        a, b = (market_text(c.product, c.region) for c in cells)
        same = cells[0].score == cells[1].score
        w.lead((f"{late} " if late else "") + (f"{upper(a)} and {b} are equally tight: {score(first)} in {when(page.get('at'), 'W')}." if same else
               f"{upper(a)} is {'looser' if q.side == 'loose' else 'tighter'} than {b}: {score(first).bare} against {score(cells[1])} in {when(page.get('at'), 'W')}."))
        w.say(f"{upper(a)} reads as {first.band_label.lower()}, and {b} as {cells[1].band_label.lower()}.")
    else:
        w.lead((f"{late} " if late else "") + f"{upper(market_text(first.product, first.region))} is the {'loosest' if q.side == 'loose' else 'tightest'} of {w.count('Markets compared', [score(c) for c in cells], '', 'Markets with a score in this comparison')} markets, at {score(first)} "
           f"in {when(page.get('at'), 'W')}.")
    if len(cells) > 1 and not pair:
        w.say(f"Next {'come' if len(cells) > 2 else 'comes'} " + listed([f"{market_text(c.product, c.region)} ({score(c).bare})" for c in cells[1:4]]) + ".")
    if first.change_4w is not None:
        w.say(f"{upper(market_text(first.product, first.region))} {rose(page.figure(w, f'{market_text(first.product, first.region)}, change over four weeks', f'{path(first)}.change_4w', 'points', period=page.get('at'), freq='W'))} over four weeks. "
              f"The part that pulls hardest is {first.lead_label.lower()}.")
    columns = [AssistantColumn(id="market", label="Market", kind="text"), AssistantColumn(id="score", label="Score, 0 to 100"), AssistantColumn(id="band", label="Reading", kind="text"),
               AssistantColumn(id="change_1w", label="On the week", unit="points", kind="change"), AssistantColumn(id="change_4w", label="Over four weeks", unit="points", kind="change"),
               AssistantColumn(id="lead", label="Pulls hardest", kind="text")]
    rows = [AssistantRow(id=f"{c.product}.{c.region}", cells=[AssistantCell(text=upper(market_text(c.product, c.region))), _num(c.score, f"{path(c)}.score"), AssistantCell(text=c.band_label), _num(c.change_1w, f"{path(c)}.change_1w"),
                                                              _num(c.change_4w, f"{path(c)}.change_4w"), AssistantCell(text=c.lead_label)],
                         to=links.screen("signals", as_of=repo.as_of, product=c.product, region=c.region)) for c in cells[:10]]
    w.table = AssistantTable(title="The two markets" if pair else "Loosest markets" if q.side == "loose" else "Tightest markets", columns=columns, rows=rows, source=page.source(), note="50 is normal for the time of year. Higher is tighter.")
    w.charts.append(AssistantBarChart(title="Tightness score, 0 to 100", unit="", categories=[upper(market_text(c.product, c.region)) for c in cells[:10]], horizontal=True, source=page.source(),
                                      series=[AssistantBars(id="score", name="Score", values=[c.score for c in cells[:10]])]))
    w.limits.append(page.get("limitations[0]"))
    w.link("Signals", "signals", product=first.product, region=first.region, at=q.at and page.get("at"))
    w.suggestions += [f"How tight is {market_text(first.product, first.region)}?", f"Why are {market_text(first.product, first.region)} stocks changing?"]
    return w.done()


def _tight_market(repo: Repo, q: TightnessInputs) -> Findings:
    w, page = Writer(repo), read(repo, "signals", "/signals/tightness", product=q.product, region=q.region, at=q.at)
    name, at = market_text(q.product, q.region), page.get("at")

    def fig(label: str, field: str, unit: str) -> Shown:
        return page.figure(w, f"{name}, {label}", field, unit, period=at, freq="W")

    score, late = fig("tightness score", "score.value", "score"), not_yet_published(repo, "W", q.at)
    if score.value is None:
        raise CannotAnswer(f"There is no tightness score for {name} in {when(at, 'W')}: {page.get('coverage_note')}", ["Which markets are tightest?"])
    w.lead((f"{late} " if late else "") + f"{upper(name)} is {page.get('band_label').lower()}: {score} in {when(at, 'W')}.")
    if page.get("change_1w") is not None and page.get("change_4w") is not None:
        w.say(f"The score {both_moves(fig('change on the week', 'change_1w', 'points'), 'on the week', fig('change over four weeks', 'change_4w', 'points'), 'over four weeks')}.")
    parts = sorted((p for p in page.get("parts") if p.points is not None), key=lambda p: -abs(p.points))
    for p in parts[:3]:
        page.quote(w, f"parts[id={p.id}].sentence")
    if page.get("sensitivity.low") is not None:
        w.say(f"With other reasonable weights, the score would be between {fig('lowest with other weights', 'sensitivity.low', 'score').bare} and {fig('highest with other weights', 'sensitivity.high', 'score').bare}.")
    if page.get("price_test"):
        page.quote(w, "price_test.later_sentence")
    columns = [AssistantColumn(id="part", label="Part", kind="text"), AssistantColumn(id="value", label="Now"), AssistantColumn(id="unit", label="Unit", kind="text"), AssistantColumn(id="average", label="Five-year average"),
               AssistantColumn(id="tightness", label="Tightness, 0 to 100"), AssistantColumn(id="points", label="Points", unit="points", kind="change")]
    rows = [AssistantRow(id=p.id, cells=[AssistantCell(text=p.label), AssistantCell(value=p.value.value, data_class=p.value.data_class, ref=p.value.ref, field=f"parts[id={p.id}].value.value"), AssistantCell(text=p.value.unit),
                                         _num(p.average, f"parts[id={p.id}].average"), _num(p.tightness, f"parts[id={p.id}].tightness"), _num(p.points, f"parts[id={p.id}].points")]) for p in parts]
    w.table = AssistantTable(title=f"What makes {name} {'tight' if score.value >= 50 else 'loose'}", columns=columns, rows=rows, source=page.source(), note="Points are added to 50, the middle of the scale.")
    history = page.get("history")
    keep = slice(-260, None)
    line = dict(id="score", name="Score", unit="", data_class=DataClass.DERIVED, dates=history.dates[keep], values=history.score[keep])
    w.charts.append(AssistantLineChart(title=f"{upper(name)}, tightness score from 0 to 100", unit="", lines=[line], source=page.source("history"),                                    # type: ignore[list-item]
                                       bands=[AssistantBand(id="weights", name="Range with other weights", dates=history.dates[keep], low=history.low[keep], high=history.high[keep])]))
    w.limits.append(page.get("limitations[0]"))
    w.link("Signals", "signals", product=q.product, region=q.region, at=q.at and at)
    w.suggestions += [f"Why are {name} stocks changing?", f"When has {market_text(q.product, main_region(q.region))} looked like this before?", "Which markets are tightest?"]
    return w.done()


# ---------------------------------------------------------------------------
# Alerts
# ---------------------------------------------------------------------------
class AlertInputs(Inputs):
    product: CoreProduct | None = None
    region: StockRegion | None = None
    count: Annotated[int, Field(ge=1, le=20)] = 10


def fill_alerts(d: Draft) -> None:
    d.product(optional=True, what="The alerts")
    d.region(STOCK_REGIONS, optional=True, what="The alerts")
    if d.r.count:
        d.put("count", min(20, d.r.count))


def alerts(repo: Repo, q: AlertInputs) -> Findings:
    w, page = Writer(repo), read(repo, "signals", "/signals/anomalies", product=q.product, region=q.region, limit=q.count)
    found, at = page.get("alerts"), page.get("at")
    total = page.figure(w, "Active alerts", "total", "", period=at, freq="W")
    w.link("Signals", "signals", product=q.product, region=q.region, params={links.TAB: "anomalies"})
    if not found:
        w.lead(f"BARREL has no active alert for that choice in {when(at, 'W')}: nothing there is far from normal.")
        w.suggestions += ["What looks unusual right now?"]
        return w.done()
    page.quote(w, "alerts[0].headline", lead=True)
    if len(found) > 1:
        w.say(f"It is the strongest of {total} active alerts in {when(at, 'W')}. The next ones follow.")
        for i in range(1, min(4, len(found))):
            page.quote(w, f"alerts[{i}].headline")
    columns = [AssistantColumn(id="market", label="Market", kind="text"), AssistantColumn(id="measure", label="Measure", kind="text"), AssistantColumn(id="value", label="Now"), AssistantColumn(id="unit", label="Unit", kind="text"),
               AssistantColumn(id="normal", label="Normal"), AssistantColumn(id="difference_pct", label="Difference", unit="%", kind="change"), AssistantColumn(id="weeks", label="Weeks"),
               AssistantColumn(id="confidence", label="Confidence", kind="text")]
    rows = []
    for i, a in enumerate(found):
        known = a.product in CORE_PRODUCTS and a.region in STOCK_REGIONS
        rows.append(AssistantRow(id=a.id, to=links.screen("signals", as_of=repo.as_of, product=a.product if known else None, region=a.region if known else None, params={links.TAB: "anomalies", links.ALERT: a.id}), cells=[
            AssistantCell(text=upper(market_text(a.product, a.region)) if known else a.region), AssistantCell(text=a.measure_label),
            AssistantCell(value=a.value.value, data_class=a.value.data_class, ref=a.value.ref, field=f"alerts[{i}].value.value") if a.value else AssistantCell(), AssistantCell(text=a.value.unit if a.value else None),
            _num(a.normal, f"alerts[{i}].normal"), _num(a.difference_pct, f"alerts[{i}].difference_pct"), _num(a.weeks, f"alerts[{i}].weeks"), AssistantCell(text=a.confidence)]))
    w.table = AssistantTable(title="Active alerts, strongest first", columns=columns, rows=rows, source=page.source())
    w.limits.append(page.get("limitations[0]"))
    top = found[0]
    if top.product in CORE_PRODUCTS and top.region in STOCK_REGIONS:
        w.suggestions += [f"Why are {market_text(top.product, top.region)} stocks changing?", f"How tight is {market_text(top.product, top.region)}?"]
    return w.done()


# ---------------------------------------------------------------------------
# Regimes
# ---------------------------------------------------------------------------
class RegimeInputs(Inputs):
    product: CoreProduct
    region: MainRegion | None = None            # none means every region
    at: date | None = None


def fill_regime(d: Draft) -> None:
    d.product(what="The regime model")
    d.region(MAIN_REGIONS, optional=d.r.has("which", "rank", "all_regions"), what="The regime model")
    d.at("W")


def regime(repo: Repo, q: RegimeInputs) -> Findings:
    w = Writer(repo)
    late = not_yet_published(repo, "W", q.at)
    lead = f"{late} " if late else ""
    board = read(repo, "signals", "/signals/regimes/board", product=q.product, at=q.at)
    if q.region:
        page, name = read(repo, "signals", "/signals/regimes", product=q.product, region=q.region, at=q.at), market_text(q.product, q.region)
        at = page.get("at")
        weeks = page.figure(w, f"{name}, weeks in this state", "weeks_in_state", "weeks", period=at, freq="W")
        w.lead(f"{lead}{upper(name)} is in the state BARREL calls \"{page.get('name').lower()}\", and has been for {weeks}.")
        chance = page.figure(w, f"{name}, probability of this state", "probability", "%", DataClass.ESTIMATED, period=at, freq="W")
        w.say(f"The model gives this state a probability of {chance} in {when(at, 'W')}.")
        if page.get("caution"):
            page.quote(w, "caution")
        state = next((s for s in page.get("states") if s.id == page.get("state")), None)
        if state:
            page.quote(w, f"states[id={state.id}].reading")
            if state.typical_weeks is not None:
                w.say(f"It usually lasts about {page.figure(w, f'{name}, usual length of this state', f'states[id={state.id}].typical_weeks', 'weeks')}.")
        if page.get("stability"):
            page.quote(w, "stability.sentence")
        w.link("Signals", "signals", product=q.product, region=q.region, at=q.at and at, params={links.TAB: "regimes"})
        w.suggestions += [f"How tight is {name}?", f"When has {name} looked like this before?"]
    else:
        cells = board.get("cells")
        w.lead(f"{lead}{upper(product_text(q.product))} by region in {when(cells[0].at, 'W')}: " + "; ".join(f"{region_text(c.region)} {c.name.lower()}" for c in cells) + ".")
        if weak := [place_text(c.region) for c in cells if c.stability == "unstable"]:
            w.say(f"BARREL rates the regimes in {listed(weak)} as unstable, so do not rely on them there.")
        w.link("Signals", "signals", product=q.product, params={links.TAB: "regimes"})
    columns = [AssistantColumn(id="region", label="Region", kind="text"), AssistantColumn(id="state", label="State", kind="text"), AssistantColumn(id="weeks", label="Weeks"), AssistantColumn(id="probability", label="Probability", unit="%"),
               AssistantColumn(id="stocks", label="Stocks against normal", unit="%", kind="change"), AssistantColumn(id="stability", label="Stability", kind="text")]
    path = lambda c: f"cells[region={c.region}]"
    w.table = AssistantTable(title=f"{upper(product_text(q.product))}, every region", columns=columns, source=board.source(), rows=[
        AssistantRow(id=c.region, to=links.screen("signals", as_of=repo.as_of, product=c.product, region=c.region, params={links.TAB: "regimes"}), cells=[
            AssistantCell(text=upper(place_text(c.region).removeprefix("the "))), AssistantCell(text=c.name), _num(c.weeks_in_state, f"{path(c)}.weeks_in_state", DataClass.ESTIMATED),
            _num(c.probability, f"{path(c)}.probability", DataClass.ESTIMATED), _num(c.stocks_pct, f"{path(c)}.stocks_pct"), AssistantCell(text=upper(c.stability))]) for c in board.get("cells")])
    w.limits.append(board.get("limitations[0]"))
    return w.done()


# ---------------------------------------------------------------------------
# Similar periods
# ---------------------------------------------------------------------------
class SimilarInputs(Inputs):
    product: CoreProduct | None = None          # none means the four main products for the whole country
    region: MainRegion = "US"
    at: date | None = None
    count: Annotated[int, Field(ge=5, le=25)] = 10


def fill_similar(d: Draft) -> None:
    named = bool(d.r.product or d.r.regions or d.context.product or d.context.previous.get("product") or d.choices.get("product"))
    if named:
        d.product(what="The search for similar periods")
        d.region(MAIN_REGIONS, default="US", what="The search for similar periods")
    else:
        d.put("region", "US", "default")
        d.assume("The question did not name a market, so this covers the four main products for the whole country.")
        d.ask("product", "One product in depth?", [(p, upper(product_text(p))) for p in CORE_PRODUCTS], required=False)
    d.at()
    if d.r.count:
        d.put("count", max(5, min(25, d.r.count)))


AHEAD = 4           # weeks after a match that the sentences describe


def similar(repo: Repo, q: SimilarInputs) -> Findings:
    if q.product is None:
        return _similar_all(repo, q)
    w, page = Writer(repo), read(repo, "signals", "/signals/analogs", product=q.product, region=q.region, at=q.at, count=q.count)
    name, at, found = market_text(q.product, q.region), page.get("at"), page.get("analogs")
    late = not_yet_published(repo, "W", q.at)
    if not found:
        raise CannotAnswer(f"No earlier week can be compared with {name} in {when(at, 'W')}.", ["When have US distillate stocks looked like this before?"])
    w.lead((f"{late} " if late else "") + f"{upper(name)} in {when(at, 'W')} looks most like {when(found[0].week, 'W')}{_how_close(page.get('match_quality'))}.")
    if len(found) > 3:
        w.say(f"The next closest weeks ended on {listed([day(a.week) for a in found[1:4]])}.")
    alike = sorted((f for f in page.get("features") if f.z is not None), key=lambda f: -abs(f.z))[:3]
    if alike:
        w.say("These are furthest from normal now, so they shaped the match most: " + "; ".join(f.label[0].lower() + f.label[1:] for f in alike) + ".")
    for measure in ("stocks", "price"):
        i = next((n for n, s in enumerate(page.get("summary")) if s.measure == measure and s.weeks == AHEAD), None)
        if i is None or page.get(f"summary[{i}].analogs.median") is None:
            continue
        s = page.get(f"summary[{i}]")
        fig = lambda label, field, unit: page.figure(w, f"{name}, {label}", f"summary[{i}].{field}", unit, period=at, freq="W")
        what = "stocks against normal" if measure == "stocks" else page.get("price_label")
        middle, low, high, usual = fig(f"{what} after the closest weeks", "analogs.median", "%"), fig(f"{what}, low case", "analogs.low", "%"), fig(f"{what}, high case", "analogs.high", "%"), fig(f"{what} after all weeks", "all_weeks.median", "%")
        w.say(f"In the four weeks after the {fig('closest weeks counted', 'analogs.count', '')} closest matches, the middle change in {what} was {middle.signed}, and most fell between {low.signed} and {high.signed}. "
              f"After all earlier weeks it was {usual.signed}.")
    page.quote(w, "verdict")
    columns = [AssistantColumn(id="week", label="Week ending", kind="date"), AssistantColumn(id="similarity", label="Closer than this share of week pairs", unit="%"),
               AssistantColumn(id="stocks", label="Stocks against normal, 4 weeks later", unit="%", kind="change"), AssistantColumn(id="price", label=f"{page.get('price_label')}, 4 weeks later", unit="%", kind="change"),
               AssistantColumn(id="spread", label=f"{page.get('spread_label')}, 4 weeks later", unit="$/bbl", kind="change")]
    h = page.get("horizons").index(AHEAD)
    year_on = lambda week: f"{pd.Timestamp(week) + pd.Timedelta(weeks=52):%Y-%m-%d}"
    rows = [AssistantRow(id=a.week, to=links.screen("replay", as_of=repo.as_of, at=a.week, product=q.product, region=q.region, params={links.FROM: a.week, links.TO: year_on(a.week)}), cells=[
        AssistantCell(text=a.week), _num(a.similarity, f"analogs[{i}].similarity"), *[_num(a.outcomes[m][h] if m in a.outcomes else None, f"analogs[{i}].outcomes.{m}[{h}]") for m in ("stocks", "price", "spread")]])
        for i, a in enumerate(found)]
    w.table = AssistantTable(title=f"Weeks most like {when(at, 'W')}, and what followed", columns=columns, rows=rows, source=page.source())
    w.limits += [page.get("limitations[0]")]
    w.link("Signals", "signals", product=q.product, region=q.region, at=q.at and at, params={links.TAB: "similar"})
    w.suggestions += [f"What usually happens to {name} stocks at this time of year?", f"How tight is {name}?"]
    return w.done()


def _how_close(quality: float | None) -> str:
    """How the best match compares with the best match of every past week."""
    return "" if quality is None else ", a close match by past standards" if quality > 75 else ", though the match is weak by past standards" if quality < 25 else ", an ordinary match by past standards"


def _similar_all(repo: Repo, q: SimilarInputs) -> Findings:
    w = Writer(repo)
    pages = {p: read(repo, "signals", "/signals/analogs", product=p, region=q.region, at=q.at, count=q.count) for p in CORE_PRODUCTS}
    at, late = pages["DISTILLATE"].get("at"), not_yet_published(repo, "W", q.at)
    w.lead((f"{late} " if late else "") + f"For the country as a whole, {when(at, 'W')} looks most like these weeks: " + listed([f"{day(page.get('analogs[0].week'))} for {product_text(p)}" for p, page in pages.items()]) + ".")
    best = max(pages, key=lambda p: pages[p].get("match_quality") or 0)
    w.say(f"The closest match is for {product_text(best)}{_how_close(pages[best].get('match_quality'))}.")
    # The public edition has no prices, so there is no such column.
    shown = [m for m in ("stocks", "price") if all(any(s.measure == m and s.weeks == AHEAD for s in page.get("summary")) for page in pages.values())]
    outcomes = {"stocks": "Stocks against normal after 4 weeks, middle case", "price": "Price after 4 weeks, middle case"}
    columns = [AssistantColumn(id="product", label="Product", kind="text"), AssistantColumn(id="week", label="Closest week ending", kind="date"), AssistantColumn(id="quality", label="Match quality, 0 to 100"),
               *[AssistantColumn(id=m, label=outcomes[m], unit="%", kind="change") for m in shown]]
    rows = []
    for p, page in pages.items():
        cells = [AssistantCell(text=upper(product_text(p))), AssistantCell(text=page.get("analogs[0].week")), _num(page.get("match_quality"), "match_quality")]
        for m in shown:
            i = next(n for n, s in enumerate(page.get("summary")) if s.measure == m and s.weeks == AHEAD)
            cells.append(_num(page.get(f"summary[{i}].analogs.median"), f"summary[{i}].analogs.median"))
        rows.append(AssistantRow(id=p, cells=cells, source=page.source(), to=links.screen("signals", as_of=repo.as_of, product=p, region=q.region)))
    after = {p: page.figure(w, f"US {product_text(p)}, stocks against normal four weeks after the closest weeks", row.cells[3].field, "%", period=at, freq="W") for (p, page), row in zip(pages.items(), rows)}
    w.say(f"Four weeks after the {pages['DISTILLATE'].figure(w, 'Closest weeks counted', 'summary[0].analogs.count', '', period=at, freq='W')} closest weeks for each product, the middle change in stocks against normal was "
          + listed([f"{x.signed} for {product_text(p)}" for p, x in after.items()]) + ".")
    w.table = AssistantTable(title="Closest earlier week for each product, United States", columns=columns, rows=rows, note="Match quality: percent of past weeks whose best match was no closer than this one.")
    w.limits.append(pages["DISTILLATE"].get("limitations[0]"))
    w.link("Signals", "signals", region="US", at=q.at and at, params={links.TAB: "similar"})
    w.suggestions += [f"When have US {product_text(p)} stocks looked like this before?" for p in ("DISTILLATE", "CRUDE")]
    return w.done()


# ---------------------------------------------------------------------------
# Prices and spreads
# ---------------------------------------------------------------------------
def _known_price(value: str) -> str:
    """The id of a price or a spread that BARREL publishes. Nothing else is accepted."""
    from ..analytics import pricing as P

    if value in P.PRICES or value in P.SPREADS:
        return value
    raise ValueError("That is not a price or a spread BARREL knows.")


PriceId = Annotated[str, AfterValidator(_known_price)]
PRICE_BUTTONS = (("WTI", "WTI crude"), ("BRENT", "Brent crude"), ("ULSD_NYH", "ULSD, New York Harbor"), ("ULSD_USGC", "ULSD, Gulf Coast"), ("GASOLINE_NYH", "Gasoline, New York Harbor"),
                 ("GASOLINE_USGC", "Gasoline, Gulf Coast"), ("JET_USGC", "Jet fuel, Gulf Coast"), ("CRACK_321_USGC_WTI", "3-2-1 crack, Gulf Coast"))
_NAMES = {"GASOLINE": "GASOLINE", "DISTILLATE": "ULSD", "ULSD": "ULSD", "DIST_LS": "ULSD", "DIST_HS": "ULSD", "JET": "JET", "RBOB": "GASOLINE", "CBOB": "GASOLINE", "GASOLINE_FIN": "GASOLINE", "GASOLINE_BC": "GASOLINE",
          "GASOLINE_RFG": "GASOLINE", "GASOLINE_CONV": "GASOLINE"}


class PriceInputs(Inputs):
    id: PriceId
    other: PriceId | None = None    # a second price to set beside it
    start: date | None = None
    end: date | None = None
    reason: bool = False            # the question asked why it moved
    unit: Literal["$/bbl", "$/gal", "c/gal"] | None = None              # None: as traders quote it
    look_for: Literal["level", "volatility", "correlation", "moves", "change"] = "level"
    direction: Literal["up", "down"] | None = None                      # the largest rises, or the largest falls. With one price: whether it rose or fell
    far_from: Literal["high", "low"] | None = None                      # "how far is it from its five-year high"
    judge: Literal["low", "high"] | None = None                         # the question asked whether it is low or high


def fill_price_id(d: Draft) -> list[str]:
    """The price or the spread: from a button, the question or the answer before. Gives back any other prices that the question names."""
    pressed = d.choices.get("id")
    if pressed and _is_price(pressed):
        d.put("id", pressed, "choice")
        return []
    ids = _prices_of(d)
    if ids:
        d.put("id", ids[0])
    elif d.context.previous.get("id"):
        d.put("id", d.context.previous["id"], "previous")
    else:
        d.ask("id", "Which price?", PRICE_BUTTONS)
    return ids[1:]


def _fill_public(d: Draft) -> list[str]:
    """The price id for the public edition. It answers with an average for the country, so what the usual reading says about places is left out."""
    try:
        others = fill_price_id(part := Draft(d.r, d.context, d.choices, d.repo))
    except CannotAnswer:                                    # EIA has no spot price for that place, and the average for the country needs none
        others = fill_price_id(part := Draft(replace(d.r, regions=[], hubs=[], states=[]), d.context, d.choices, d.repo))
    if "id" in part.values:
        d.put("id", part.values["id"], part.origins["id"])
    d.asks += part.missing
    return others


def fill_price(d: Draft) -> None:
    r = d.r
    others = _fill_public(d) if d.repo.edition == "public" else fill_price_id(d)
    if others and not (r.since or r.period or r.back):
        d.put("other", others.pop(0))
    if others:
        d.caution(f"This answer covers only a part of the question. It leaves out {listed([price_name(x) for x in others])}.")
    if r.has("correlated", "volatile"):
        if r.since or r.period or r.back:
            d.caution("BARREL measures this over the last sixty trading days, not over the time in your question.")
    elif r.since:
        d.put("start", d.start(d.repo.latest_period("D").date()))
        d.put("end", r.period.end if r.period else d.repo.latest_period("D").date())
    elif r.period:
        d.put("start", r.period.start)
        d.put("end", r.period.end)
    elif r.ago:                                                         # "what was ULSD a year ago"
        d.put("start", d.back_from("D"))
        d.put("end", d.values["start"])
    elif r.has("last_month"):
        this = d.repo.latest_period("D").replace(day=1)
        d.put("start", (this - pd.DateOffset(months=1)).date())
        d.put("end", (this - pd.Timedelta(days=1)).date())
    elif r.back:
        last = d.repo.latest_period("D").date()
        d.put("start", back_to(r.back, last))
        d.put("end", last)
    elif r.has("it") and r.has("change"):                               # "how much has it moved this week?" after an older price is about now
        d.put("start", None)
        d.put("end", None)
        d.put("judge", None)
    if r.has("why"):
        d.put("reason", True)
    if unit := next(iter(r.names.get("price_unit", [])), None):
        d.put("unit", unit)
    if r.has("correlated") and d.values.get("other"):                   # BARREL measures this for each spread, so two prices need the spread between them
        from ..analytics import pricing as P

        fuel = lambda id: P.PRICES[id].product if id in P.PRICES else id
        pair = {d.values["id"], d.values["other"]}
        found = next((s for s, x in P.SPREADS.items() if {leg for leg, _ in x.legs} == pair), None) or next((s for s, x in P.SPREADS.items() if len(x.legs) == 2 and sorted(fuel(leg) for leg, _ in x.legs) == sorted(map(fuel, pair))), None)
        if found is None:
            raise CannotAnswer(f"BARREL measures how closely two prices move together only where it follows the spread between them. It follows none between {price_name(d.values['id'])} and {price_name(d.values['other'])}.", ["How closely do WTI and Brent move together?"])
        d.put("id", found)
        d.put("other", None)
    if r.has("correlated", "volatile"):
        d.put("look_for", "correlation" if r.has("correlated") else "volatility")
    elif r.has("rank") and (r.has("change") or r.direction) and not others:         # "the largest moves of New York ULSD since 2020"
        d.put("look_for", "moves")
        if r.direction:
            d.put("direction", r.direction)
    elif r.target in {"high", "low"} and not (r.since or r.period or r.back or others or d.values.get("other")):
        d.put("far_from", r.target)
    elif r.asks_if and r.direction and not (r.since or r.period or r.back or others or d.values.get("other")):          # "did ULSD rise yesterday"
        d.put("direction", r.direction)
    elif r.has("change") and not (r.since or r.period or r.back or r.ago or others or d.values.get("other")):          # "how much has ULSD moved this week"
        d.put("look_for", "change")
    if r.has("last_time"):
        d.caution("BARREL does not search a price for the last time it stood at a level. This shows where the price is now, and the chart shows the last five years.")
    if r.asks_if and r.standing:
        d.put("judge", r.standing)


def _is_price(value: str) -> bool:
    try:
        return bool(_known_price(value))
    except ValueError:
        return False


def _prices_of(d: Draft) -> list[str]:
    """Every price that the question names, in its own order. Two prices with a spread between them give the spread, because its answer shows both."""
    r, crack = d.r, d.r.has("crack") or "crack" in d.r.terms
    fuels: dict[str, str] = {}
    for p in r.products:
        if p in _NAMES:
            fuels.setdefault(_NAMES[p], p)
    spots: dict[str, tuple[str | None, str | None]] = {}
    for hub, region in [*((h, None) for h in r.hubs), *((None, x) for x in r.regions)]:
        if code := _spot(hub, region):
            spots.setdefault(code, (hub, region))
    if not crack:
        if len(fuels) == 1 and "JET" not in fuels and len(spots) == 2 and "USGC" in spots:
            far, fuel = next(c for c in spots if c != "USGC"), next(iter(fuels))
            return [f"{'DIESEL' if far == 'LA' and fuel == 'ULSD' else fuel}_{far}_USGC"]
        if set(fuels) == {"JET", "ULSD"} and set(spots) <= {"USGC"}:
            return ["REGRADE_USGC"]
    oils = [] if crack else [m for m in r.markets if m in {"WTI", "BRENT"}]
    if len(fuels) < 2 and len(spots) < 2 and not (fuels and oils) or r.regions and not spots or set(oils) == {"WTI", "BRENT"} and not fuels:
        return [id] if (id := _stands_in(d, _price_of(d))) else []
    if not spots and "JET" in fuels:                                    # jet has a price on the Gulf Coast only, so the others follow it there
        spots = {"USGC": (None, "P3")}
    out = list(oils)
    for product in fuels.values() or [None]:
        for hub, region in list(spots.values()) or [(None, None)]:
            part = Draft(replace(r, products=[product] if product else r.products, hubs=[hub] if hub else [], regions=[region] if region else [], markets=r.markets if crack else [], cues=r.cues - {"compare", "spread", "arb"}), Context(), {}, d.repo)
            if (id := _price_of(part)) and id not in out:
                out.append(id)
            for text in part.assumptions:
                d.assume(text)
    return out


def _stands_in(d: Draft, id: str | None) -> str | None:
    """Says which price answers for a grade that has none of its own. A silent swap would pass for the price that was asked for."""
    asked = next((p for p in d.r.products if p in {"RBOB", "CBOB", "GASOLINE_RFG"}), None)
    heating = "HEATING_OIL" in d.r.names.get("grade", [])
    if id and asked and "GASOLINE" in id and not id.startswith("GASOLINE_LA"):
        d.caution(f"BARREL has no {product_text(asked)} price for New York Harbor or the Gulf Coast. This uses conventional gasoline, which has another specification.")
    elif id and heating and "HEATING" not in id and "ULSD" in id:
        d.caution("BARREL has no crack or spread for heating oil of its own. This uses ULSD.")
    return id


def _spot(hub: str | None, region: str | None) -> str | None:
    """The market of a place that has its own prices."""
    return "NYH" if hub == "NYH" or (region or "").startswith("P1") else {"P5": "LA", "P3": "USGC"}.get(region or "")


def _price_of(d: Draft) -> str | None:
    """The price or spread a question means. Where a place is missing it takes the usual one, and says so."""
    r = d.r
    place = _spot("NYH" if "NYH" in r.hubs else None, r.region)
    if r.region in {"P2", "P4"}:
        raise CannotAnswer(f"EIA has no free spot price for {place_text(r.region)}.", ["What is the Gulf Coast ULSD price?", "What is the 3-2-1 crack?"])
    named = [m for m in r.markets]
    fuel = next((_NAMES[p] for p in r.products if p in _NAMES), None)
    if {"WTI", "BRENT"} <= set(named):
        return "WTI_BRENT"
    if r.has("crack") or "crack" in r.terms:
        crude = "BRENT" if "BRENT" in named else "WTI"
        if place == "NYH" and fuel != "JET":
            if crude == "WTI" and "WTI" in named:
                d.assume("BARREL measures New York Harbor cracks on Brent, the crude that prices that market.")
            crude = "BRENT"
        else:
            if place in {"NYH", "LA"}:
                d.assume("BARREL has this crack for the Gulf Coast only.")
            place = "USGC"
        kind = fuel or ("532" if "crack_532" in r.terms else "321")
        if not fuel and "crack_321" not in r.terms and "crack_532" not in r.terms:
            d.assume("The question did not name a crack, so this uses the 3-2-1: three barrels of crude against two of gasoline and one of ULSD.")
        if not _is_price(id := f"CRACK_{kind}_{place}_{crude}"):                    # the 5-3-2 has no version for New York Harbor
            d.assume("BARREL has this crack for the Gulf Coast only.")
            id = f"CRACK_{kind}_USGC_WTI"
        return id
    spread = next((m for m in named if m in {"WTI_BRENT", "REGRADE_USGC", "HEATING_OIL_ULSD_NYH"}), None)
    if spread:
        return spread
    if r.has("spread", "arb") or r.has("fair") and not (r.asks_if and r.standing) or (r.has("compare") and fuel and len(r.regions) + len(r.hubs) > 1):
        if {"JET", "ULSD"} <= {_NAMES.get(p) for p in r.products}:
            return "REGRADE_USGC"
        if "CRUDE" in r.products or named:
            return "WTI_BRENT"
        if fuel == "JET":
            raise CannotAnswer("EIA has a free jet fuel price for the Gulf Coast only, so there is no regional jet spread.", ["What is the jet regrade?", "What is the Gulf Coast jet fuel price?"])
        if not fuel:
            d.assume("The question did not name a product, so this uses ULSD.")
        return f"{'DIESEL' if place == 'LA' and fuel != 'GASOLINE' else fuel or 'ULSD'}_{'LA' if place == 'LA' else 'NYH'}_USGC"
    if named:
        return named[0]
    if r.price_only:
        return "PROPANE_MB"
    if "CRUDE" in r.products:
        d.assume("Crude has more than one price. This uses WTI at Cushing.")
        return "WTI"
    if fuel == "JET":
        if place in {"NYH", "LA"}:
            d.assume("EIA has a free jet fuel price for the Gulf Coast only, so this uses that one.")
        return "JET_USGC"
    if fuel and "HEATING_OIL" in r.names.get("grade", []) and place in {None, "NYH"}:           # it has a price of its own there
        return "HEATING_OIL_NYH"
    if fuel:
        if place is None:
            d.assume("The question did not name a place, so this uses New York Harbor.")
            d.ask("id", "Another place?", [b for b in PRICE_BUTTONS if b[0].startswith(fuel) and not b[0].endswith("_NYH")], required=False)
        return f"{'DIESEL' if place == 'LA' and fuel == 'ULSD' else fuel}_{place or 'NYH'}"
    if r.products:
        raise CannotAnswer(f"EIA has no free spot price for {product_text(r.products[0])}.", ["What is the New York Harbor ULSD price?"])
    return None


def price(repo: Repo, q: PriceInputs) -> Findings:
    if repo.edition == "public":
        from . import averages

        return averages.price(repo, q)
    if q.look_for == "moves":
        return _price_moves_over(repo, q)
    if q.start and q.end:
        return _price_over(repo, q)
    if q.other:
        return _two_prices(repo, q)
    w, page = Writer(repo), read(repo, "prices", "/prices/detail", id=q.id, unit=q.unit)
    row = page.get("row")
    name = price_name(q.id)

    def fig(label: str, field: str, unit: str = "", cls: DataClass | str = DataClass.DERIVED) -> Shown:
        return page.figure(w, f"{name}{', ' if label else ''}{label}", f"row.{field}", unit or row.unit, cls, period=row.date, freq="D")

    now = w.figure(name, row.value, row.unit, DataClass.REPORTED, period=row.date, freq="D", ref=row.ref) if row.ref and row.unit == row.native_unit else fig("", "value")
    edge = getattr(row, f"{q.far_from}_5y", None) if q.far_from else None
    if edge is not None:
        end = fig(f"five-year {q.far_from}", f"{q.far_from}_5y")
        gap = w.work(f"{name}, gap to its five-year {q.far_from}", "difference", [now, end], row.unit, f"The latest price minus the five-year {q.far_from}", period=row.date, freq="D")
        w.lead(f"{upper(name)} {'stands at' if is_nil(gap) else f'is {gap.size} ' + ('below' if gap.value < 0 else 'above')} its five-year {q.far_from}{'' if is_nil(gap) else f' of {end}'}: it was {now} on {day(row.date)}.")
    elif q.direction and q.look_for == "level" and row.change is not None:
        moved = fig("change on the day", "change")
        w.lead(f"{upper(name)} did not change on {day(row.date)}, the latest day that EIA has published. It stood at {now}." if is_nil(moved) else
               f"{'Yes' if (moved.value > 0) == (q.direction == 'up') else 'No'}: {name} {rose(moved)} to {now} on {day(row.date)}, the latest day that EIA has published.")
    elif q.look_for == "change" and row.change_week is not None:
        w.lead(f"{upper(name)} {rose(fig('change over five trading days', 'change_week'))} over five trading days, to {now} on {day(row.date)}.")
    elif first := _asked_first(w, page, q, row, name, fig):
        w.lead(first)
        w.say(f"{upper(name)} was {now} on {day(row.date)}.")
    else:
        w.lead(f"{upper(name)} was {now} on {day(row.date)}.")
    if row.change is not None and row.change_week is not None:
        w.say(f"It {rose(fig('change on the day', 'change'))} on the day." if q.look_for == "change" else f"It {both_moves(fig('change on the day', 'change'), 'on the day', fig('change over five trading days', 'change_week'), 'over five trading days')}.")
    if row.average_5y is not None and row.percentile_5y is not None:
        whole = "Over every season, the" if q.judge else "The"
        w.say(f"{whole} five-year average is {fig('five-year average', 'average_5y')}. The price is higher than on {fig('share of the last five years below this price', 'percentile_5y', '%')} of days in that time." if row.kind == "price" else
              f"{whole} five-year average is {fig('five-year average', 'average_5y')}. The spread is higher than on {fig('share of the last five years below this level', 'percentile_5y', '%')} of days in that time.")
    if row.yoy is not None:
        yoy = fig("change on the year", "yoy")
        w.say(f"It is {'the same as' if is_nil(yoy) else f'{yoy.size} ' + ('higher than' if yoy.value > 0 else 'lower than')} a year ago.")
    if page.get("legs"):
        w.say("It is made of " + listed([f"{price_name(leg.id)} at {page.figure(w, leg.name, f'legs[id={leg.id}].price', freq='D')}" for leg in page.get("legs")]) + ".")
        if q.reason:
            _legs_moved(w, repo, page, row)
    elif q.reason:
        w.say("The data show how far this price moved. They do not say why it moved.")
    for i, f in enumerate(row.flags):
        w.limits.append(f.text)
    if row.note:
        w.limits.append(row.note)
    w.charts.append(AssistantLineChart(title=f"{upper(name)}, five years", unit=row.unit, lines=[page.get("history")], source=page.source("history")))
    w.link("Prices", "prices", params={links.PRICE: q.id})
    w.suggestions += ["What is the 3-2-1 crack?", "How wide is the New York Harbor ULSD premium over the Gulf Coast?", "Which prices moved most this week?"][: 2 if q.id != "CRACK_321_USGC_WTI" else 3]
    return w.done()


def _asked_first(w: Writer, page: Page, q: PriceInputs, row: Any, name: str, fig: Any) -> str | None:
    """The answer to a question that is not about the level: how much a price moves, whether two prices move together, or whether it is high."""
    if q.look_for == "correlation":
        if row.correlation is None:
            raise CannotAnswer("BARREL measures how closely two prices move together, so name two of them.", ["How closely do WTI and Brent move together?"])
        c = page.figure(w, f"{name}, correlation of daily changes", "row.correlation", "", DataClass.DERIVED, period=row.date, freq="D", digits=2)
        w.limits.append("A correlation of 1 means that two prices move in step, and 0 means that they do not. It covers daily changes over the last 60 trading days, and it changes with the market.")
        chart = page.get("correlation")
        if chart:
            w.charts.append(AssistantLineChart(title=f"How closely both sides move together: {name}", unit="", lines=[chart], source=page.source("correlation"), note=chart.note))
        sides = listed([price_name(leg.id) for leg in page.get("legs")]) or name
        return f"The daily changes of {sides} had a correlation of {c} over the last sixty trading days."
    if q.look_for == "volatility":
        if row.volatility is not None:
            v = page.figure(w, f"{name}, volatility", "row.volatility", "%", DataClass.DERIVED, period=row.date, freq="D")
            text = f"{upper(name)} has had a volatility of {v} a year over the last sixty trading days."
        elif row.swing is not None:
            text = f"{upper(name)} has moved by {page.figure(w, f'{name}, typical daily change', 'row.swing', row.unit, DataClass.DERIVED, period=row.date, freq='D')} on a typical day over the last sixty trading days."
        else:
            raise CannotAnswer(f"BARREL has too few prices to measure how much {name} moves.", ["What is the New York Harbor ULSD price?"])
        moves = page.get("movement")
        w.charts.append(AssistantLineChart(title=f"{moves.name}: {name}", unit=moves.unit, lines=[moves], source=page.source("movement"), note=moves.note))
        return text
    if q.judge and row.season is not None and row.season.percentile is not None:
        season = row.season
        side = "high" if season.deviation > 0 else "low"
        gap = page.figure(w, f"{name}, latest week against the five-year average", "row.season.deviation", row.unit, DataClass.DERIVED, period=season.period, freq="W")
        if is_nil(gap):
            return f"No. {upper(name)} is in line with the five-year average for the time of year."
        return f"{'Yes' if side == q.judge else 'No'}. {upper(name)} averaged {gap.size} {'above' if gap.value > 0 else 'below'} the five-year average for the time of year in {when(season.period, 'W')}."
    return None


def _two_prices(repo: Repo, q: PriceInputs) -> Findings:
    """Two prices in the unit of the first one, and the gap between them when both are from the same day."""
    w, pages = Writer(repo), [read(repo, "prices", "/prices/detail", id=q.id)]
    if q.unit:
        pages = [read(repo, "prices", "/prices/detail", id=q.id, unit=q.unit)]
    unit = pages[0].get("row.unit")
    pages.append(read(repo, "prices", "/prices/detail", id=q.other))
    if pages[1].get("row.unit") != unit:
        pages[1] = read(repo, "prices", "/prices/detail", id=q.other, unit=unit)
    rows, names = [p.get("row") for p in pages], [price_name(q.id), price_name(q.other)]

    def fig(i: int, label: str, field: str) -> Shown:
        return pages[i].figure(w, f"{names[i]}{', ' if label else ''}{label}", f"row.{field}", unit, DataClass.DERIVED, period=rows[i].date, freq="D")

    now = [w.figure(names[i], x.value, x.unit, DataClass.REPORTED, period=x.date, freq="D", ref=x.ref) if x.ref and x.unit == x.native_unit else fig(i, "", "value") for i, x in enumerate(rows)]      # a converted price opens the converted figure
    if rows[0].date == rows[1].date:
        gap = w.work(f"{names[0]} minus {names[1]}", "difference", now, unit, "The first price minus the second", period=rows[0].date, freq="D")
        much = "the same" if is_nil(gap) else f"{gap.size} {'lower' if gap.value > 0 else 'higher'}"
        w.lead(f"{upper(names[0])} was {now[0]} on {day(rows[0].date)}, and {names[1]} was {now[1]}, {much}.")
    else:
        w.lead(f"{upper(names[0])} was {now[0]} on {day(rows[0].date)}, and {names[1]} was {now[1]} on {day(rows[1].date)}.")
    if all(x.change_week is not None for x in rows):
        w.say(f"Over five trading days, {names[0]} {rose(fig(0, 'change over five trading days', 'change_week'))} and {names[1]} {rose(fig(1, 'change over five trading days', 'change_week'))}.")
    if all(x.average_5y is not None for x in rows):
        w.say(f"Their five-year averages are {fig(0, 'five-year average', 'average_5y')} and {fig(1, 'five-year average', 'average_5y')}.")
    fields = (("value", "Price", "number"), ("change", "Change on the day", "change"), ("change_week", "Over five trading days", "change"), ("yoy", "On the year", "change"), ("average_5y", "Five-year average", "number"))
    w.table = AssistantTable(title="The two prices", source=pages[0].source("row"), columns=[AssistantColumn(id="name", label="Price", kind="text"), AssistantColumn(id="date", label="Date", kind="date"), *(AssistantColumn(id=f, label=label, unit=unit, kind=kind) for f, label, kind in fields)],
                             rows=[AssistantRow(id=x.id, source=page.source("row"), to=links.screen("prices", as_of=repo.as_of, params={links.PRICE: x.id}), cells=[AssistantCell(text=upper(name)), AssistantCell(text=x.date), *(_num(getattr(x, f), f"row.{f}") for f, *_ in fields)])
                                   for page, x, name in zip(pages, rows, names)])
    w.charts.append(AssistantLineChart(title=f"{upper(names[0])} and {names[1]}, five years", unit=unit, lines=[p.get("history") for p in pages], source=pages[0].source("history")))
    for x in rows:
        w.limits += [*(f.text for f in x.flags), x.note or ""]
    w.link("Prices", "prices", params={links.PRICE: q.id})
    w.suggestions += [f"What is {name}?" if name.startswith("the ") else f"What is the {name} price?" for name in names] + ["Which prices moved most this week?"]
    return w.done()


def _price_moves_over(repo: Repo, q: PriceInputs) -> Findings:
    """The largest moves of one price over five trading days. Two moves share no day, so one spike counts once."""
    w, name = Writer(repo), price_name(q.id)
    last = repo.latest_period("D").date()
    page = read(repo, "prices", "/prices/history", ids=q.id, unit=q.unit, start=q.start or date(1980, 1, 1), end=q.end or last)
    line = page.get("lines[0]")
    days, values = pd.DatetimeIndex(line.dates), line.values
    step = 5
    moves = [(i, values[i] - values[i - step]) for i in range(step, len(values)) if None not in (values[i], values[i - step]) and (days[i] - days[i - step]).days <= 12]            # a gap in the record is no move
    moves = [m for m in moves if q.direction is None or (m[1] > 0) == (q.direction == "up")]
    if not moves:
        raise CannotAnswer(f"EIA has too few prices of {name} in that time to rank its moves.", [f"What is the {name.removeprefix('the ')} price?"])
    shown: list[tuple[int, float]] = []
    for i, move in sorted(moves, key=lambda m: -abs(m[1])):
        if all(abs(i - k) >= step for k, _ in shown):
            shown.append((i, move))
        if len(shown) == 10:
            break
    at = lambda i: page.figure(w, name, f"lines[0].values[{i}]", line.unit, line.data_class, period=line.dates[i], freq="D")
    change = lambda i: w.work(f"{name}, change over five trading days", "difference", [at(i), at(i - step)], line.unit, "The price on this day minus the price five trading days before", period=line.dates[i], freq="D")
    word, since = {"up": "rise", "down": "fall", None: "move"}[q.direction], f"since {day(q.start)}" if q.start else "on record"
    first = shown[0][0]
    w.lead(f"The largest {word} of {name} over five trading days {since} was {change(first).size if q.direction else change(first).signed}, to {at(first)} on {day(line.dates[first])}.")
    if len(shown) > 1:
        w.say(f"Next {'come' if len(shown) > 2 else 'comes'} " + listed([f"{change(i).signed} to {day(line.dates[i])}" for i, _ in shown[1:4]]) + ".")
    if not q.start:
        w.say(f"EIA's record of this price starts in {days[0]:%Y}.")
    w.table = AssistantTable(title=f"The largest {word}s of {name} over five trading days", source=page.source(), columns=[
        AssistantColumn(id="date", label="To", kind="date"), AssistantColumn(id="change", label="Change", unit=line.unit, kind="change"), AssistantColumn(id="before", label="Before", unit=line.unit), AssistantColumn(id="after", label="After", unit=line.unit)],
        rows=[AssistantRow(id=line.dates[i], cells=[AssistantCell(text=line.dates[i]), cell(change(i)), cell(at(i - step)), cell(at(i))]) for i, _ in shown])
    w.charts.append(AssistantLineChart(title=upper(name), unit=line.unit, lines=[line], source=page.source("lines[0]")))
    w.limits.append("The table shows moves that share no trading day, so one long rise can fill more than one line.")
    w.link("Prices", "prices", params={links.PRICE: q.id})
    w.suggestions += [f"How volatile is {name}?", "What were the largest price moves since 2010?"]
    return w.done()


def price_name(id: str) -> str:
    """The name inside a sentence: "New York Harbor ULSD", "the gap between New York Harbor and Gulf Coast ULSD"."""
    fixed = {"WTI": "WTI crude at Cushing", "BRENT": "Brent crude", "GASOLINE_NYH": "New York Harbor gasoline", "GASOLINE_USGC": "Gulf Coast gasoline", "ULSD_NYH": "New York Harbor ULSD", "ULSD_USGC": "Gulf Coast ULSD",
             "HEATING_OIL_NYH": "New York Harbor heating oil", "JET_USGC": "Gulf Coast jet fuel", "GASOLINE_LA": "Los Angeles gasoline", "DIESEL_LA": "Los Angeles diesel", "PROPANE_MB": "Mont Belvieu propane",
             "ULSD_NYH_USGC": "the premium of New York Harbor ULSD over the Gulf Coast", "GASOLINE_NYH_USGC": "the premium of New York Harbor gasoline over the Gulf Coast",
             "DIESEL_LA_USGC": "the premium of Los Angeles diesel over Gulf Coast ULSD", "GASOLINE_LA_USGC": "the premium of Los Angeles gasoline over the Gulf Coast", "WTI_BRENT": "WTI minus Brent",
             "REGRADE_USGC": "the Gulf Coast jet regrade", "HEATING_OIL_ULSD_NYH": "New York Harbor heating oil minus ULSD"}
    if id in fixed:
        return fixed[id]
    _, kind, place, crude = id.split("_")
    where, on = {"USGC": "Gulf Coast", "NYH": "New York Harbor"}[place], {"WTI": "WTI", "BRENT": "Brent"}[crude]
    return f"the {where} {kind[0]}-{kind[1]}-{kind[2]} crack on {on}" if kind.isdigit() else f"the {where} {'ULSD' if kind == 'ULSD' else 'jet fuel' if kind == 'JET' else 'gasoline'} crack on {on}"


def _legs_moved(w: Writer, repo: Repo, page: Page, row: Any) -> None:
    """How far each price in a spread moved over five trading days, in the unit of the spread."""
    bits = []
    for leg in page.get("legs"):
        own = read(repo, "prices", "/prices/detail", id=leg.id, unit=row.unit)
        bits.append(f"{price_name(leg.id)} {rose(own.figure(w, f'{leg.name}, change over five trading days', 'row.change_week', row.unit, period=own.get('row.date'), freq='D'))}")
    w.say(f"Over five trading days, {listed(bits)}. The spread moves with the difference between them.")


def _price_on(repo: Repo, q: PriceInputs) -> Findings:
    """The price of one day in the past, beside the price now. A weekend or a holiday takes the last trading day before it."""
    w, name, wanted = Writer(repo), price_name(q.id), q.start.isoformat()
    page = read(repo, "prices", "/prices/history", ids=q.id, unit=q.unit, start=q.start - timedelta(days=366))
    line = page.get("lines[0]")
    i = max((n for n, d in enumerate(line.dates) if str(d) <= wanted and line.values[n] is not None), default=None)
    if i is None or (q.start - date.fromisoformat(str(line.dates[i])[:10])).days > 10:
        raise CannotAnswer(f"EIA published no price for {name} on {day(q.start)}.", [f"What is the {name.removeprefix('the ')} price?"])
    at = lambda n, label: page.figure(w, f"{name}, {label}", f"lines[0].values[{n}]", line.unit, line.data_class, period=line.dates[n], freq="D")
    then, last = at(i, "price on the day"), len(line.values) - 1
    now_page = read(repo, "prices", "/prices/detail", id=q.id, unit=q.unit) if q.judge else None
    if now_page and now_page.get("row.average_5y") is not None and now_page.get("row.unit") == line.unit:          # "is that high?" after the price of an earlier day
        usual = now_page.figure(w, f"{name}, average of the last five years", "row.average_5y", line.unit, DataClass.DERIVED, period=now_page.get("row.date"), freq="D")
        gap = w.work(f"{name}, gap to the average of the last five years", "difference", [then, usual], line.unit, "The price on that day minus the average of the last five years", period=line.dates[i], freq="D")
        verdict = "No" if is_nil(gap) or (gap.value > 0) != (q.judge == "high") else "Yes"
        w.lead(f"{verdict}: at {then} on {day(line.dates[i])}, {name} was " + (f"in line with the average of the last five years, {usual}." if is_nil(gap) else f"{gap.size} {'above' if gap.value > 0 else 'below'} the average of the last five years, {usual}."))
    else:
        w.lead(f"{upper(name)} was {then} on {day(line.dates[i])}.")
    if str(line.dates[i])[:10] != wanted:
        w.assumptions.append(f"EIA has no price for {day(q.start)}, so this uses the last trading day before it.")
    if last > i:
        now = at(last, "latest price")
        gap = w.work(f"{name}, change since then", "difference", [now, then], line.unit, "Latest price minus the price on that day", period=line.dates[last], freq="D")
        w.say(f"It has {rose(gap, 'risen', 'fallen')} since then, to {now} on {day(line.dates[last])}." if not is_nil(gap) else f"It is the same now: {now} on {day(line.dates[last])}.")
    if q.reason:
        w.say("The data show how far this price moved. They do not say why it moved.")
        w.suggestions.append(f"What happened in {q.start:%B %Y}?")
    w.charts.append(AssistantLineChart(title=upper(name), unit=line.unit, lines=[line], source=page.source("lines[0]")))
    w.link("Prices", "prices", params={links.PRICE: q.id})
    w.suggestions.append(f"What is the {name} price?" if not name.startswith("the ") else "What is the 3-2-1 crack?")
    return w.done()


def _price_over(repo: Repo, q: PriceInputs) -> Findings:
    """The average, high and low of a price over a period in the past."""
    if q.start == q.end and q.start is not None:
        return _price_on(repo, q)
    w, name = Writer(repo), price_name(q.id)
    page = read(repo, "prices", "/prices/history", ids=q.id, unit=q.unit, start=q.start, end=q.end)
    line = page.get("lines[0]")
    if not line.values:
        raise CannotAnswer(f"EIA published no price for {name} between {day(q.start)} and {day(q.end)}.", [f"What is the {name.removeprefix('the ')} price?"])
    last = line.dates[-1]
    cls = line.data_class
    at = lambda i, label: page.figure(w, f"{name}, {label}", f"lines[0].values[{i}]", line.unit, cls, period=line.dates[i], freq="D")
    if len(line.values) == 1:
        w.lead(f"{upper(name)} was {at(len(line.values) - 1, 'price on the day')} on {day(last)}.")
    else:
        mean = w.figure(f"{name}, average", float(pd.Series(line.values, dtype=float).mean()), line.unit, DataClass.DERIVED, period=last, freq="D", source=page.source("lines[0].values"),
                        working=AssistantWorking(rule="average", text="Average of every daily price in the period", of=[]))
        high, low = max(range(len(line.values)), key=lambda i: line.values[i]), min(range(len(line.values)), key=lambda i: line.values[i])
        w.lead(f"{upper(name)} averaged {mean} from {day(line.dates[0])} to {day(last)}.")
        w.say(f"The highest was {at(high, 'highest')} on {day(line.dates[high])}, and the lowest was {at(low, 'lowest')} on {day(line.dates[low])}.")
        first, final = at(0, "first"), at(len(line.values) - 1, "last")
        change = w.work(f"{name}, change over the period", "difference", [final, first], line.unit, "Last price minus the first one", period=last, freq="D")
        w.say(f"It started at {first} and ended at {final}: it {rose(change)}.")
    if q.reason:
        w.say("The data show how far this price moved. They do not say why it moved.")
        w.suggestions.append(f"What happened in {q.start:%B %Y}?")
    w.charts.append(AssistantLineChart(title=f"{upper(name)}", unit=line.unit, lines=[line], source=page.source("lines[0]")))
    w.link("Prices", "prices", params={links.PRICE: q.id})
    w.suggestions.append(f"What is the {name} price?" if not name.startswith("the ") else "What is the 3-2-1 crack?")
    return w.done()


# ---------------------------------------------------------------------------
# Which prices moved most
# ---------------------------------------------------------------------------
#: The region of each place with a spot price. Brent, from the North Sea, has none.
_REGION_OF_PLACE = {"New York Harbor": "P1", "Cushing, Oklahoma": "P2", "US Gulf Coast": "P3", "Mont Belvieu, Texas": "P3", "Los Angeles": "P5"}


class PriceMoveInputs(Inputs):
    side: Literal["both", "down", "up"] = "both"
    region: Literal["P1", "P2", "P3", "P5"] | None = None
    count: Annotated[int, Field(ge=1, le=11)] = 11


def fill_price_moves(d: Draft) -> None:
    if d.r.direction:
        d.put("side", d.r.direction)
    if hub := {"NYH": "P1", "CUSHING": "P2"}.get(d.r.hubs[0] if d.r.hubs else ""):
        d.put("region", hub)
    elif d.r.region != "US":
        d.region(("P1", "P2", "P3", "P5"), optional=True, what="BARREL's list of spot prices")
    if d.r.count:
        d.put("count", min(11, d.r.count))


def price_moves(repo: Repo, q: PriceMoveInputs) -> Findings:
    """Every spot price, ranked by its percentage move over five trading days."""
    w, page = Writer(repo), read(repo, "prices", "/prices/board")
    found: list[tuple[Any, Shown, Shown, Shown]] = []
    for g in page.get("groups"):
        for row in g.rows:
            if row.kind != "price" or row.value is None or row.change_week is None or q.region not in {None, _REGION_OF_PLACE.get(row.place)}:
                continue
            name, path = price_name(row.id), f"groups[id={g.id}].rows[id={row.id}]"
            now = w.figure(name, row.value, row.unit, DataClass.REPORTED, period=row.date, freq="D", ref=row.ref)
            change = page.figure(w, f"{name}, change over five trading days", f"{path}.change_week", row.unit, period=row.date, freq="D")
            before = w.work(f"{name}, five trading days before", "difference", [now, change], row.unit, "Latest price minus the change since then")
            share = w.work(f"{name}, percentage change over five trading days", "percent_change", [now, before], "%", "Latest price against the price five trading days before")
            if share.value is not None and (q.side == "both" or (share.value < 0) == (q.side == "down")):
                found.append((row, now, change, share))
    if not found:
        what = {"down": "fell", "up": "rose", "both": "moved"}[q.side]
        raise CannotAnswer(f"No spot price{f' {in_place(q.region)}' if q.region else ''} {what} over the last five trading days.", ["Which prices moved most this week?"])
    found.sort(key=lambda x: -abs(x[3].value))
    row, now, _, share = found[0]
    w.lead(f"{upper(price_name(row.id))} moved most over five trading days: it {rose(share)} to {now} on {day(row.date)}.")
    if len(found) > 1:
        w.say(f"Next {'come' if len(found) > 2 else 'comes'} {listed([f'{price_name(x.id)} ({s.signed})' for x, _, _, s in found[1:4]])}.")
    columns = [AssistantColumn(id="name", label="Price", kind="text"), AssistantColumn(id="value", label="Latest"), AssistantColumn(id="unit", label="Unit", kind="text"),
               AssistantColumn(id="change", label="Over five trading days", kind="change"), AssistantColumn(id="share", label="Over five trading days", unit="%", kind="change"), AssistantColumn(id="date", label="Date", kind="date")]
    shown = found[:q.count]
    w.table = AssistantTable(title="Spot prices, largest move first", columns=columns, source=page.source(), rows=[AssistantRow(id=x.id, cells=[
        AssistantCell(text=upper(price_name(x.id))), cell(a), AssistantCell(text=x.unit), cell(b), cell(s), AssistantCell(text=x.date)]) for x, a, b, s in shown])
    w.charts.append(AssistantBarChart(title="Change over five trading days", unit="%", categories=[upper(price_name(x.id)) for x, *_ in shown], horizontal=True, diverging=True,
                                      series=[AssistantBars(id="share", name="Change", values=[s.value for *_, s in shown])]))
    w.limits.append(page.get("limitations[0]"))
    w.link("Prices", "prices")
    w.suggestions += ["Which markets experienced the largest changes this week?", "What is the 3-2-1 crack?"]
    return w.done()


# ---------------------------------------------------------------------------
# Fair value
# ---------------------------------------------------------------------------
class FairInputs(Inputs):
    pass


def fill_fair(d: Draft) -> None:
    if d.r.product and d.r.product not in {"DISTILLATE", "ULSD"} or d.r.region in {"P2", "P4", "P5"}:
        raise CannotAnswer("BARREL has a fair value for one spread only: New York Harbor ULSD over the Gulf Coast.", ["Is the New York Harbor ULSD spread rich or cheap?"])
    if not d.r.product:
        d.assume("BARREL has a fair value for one spread only: New York Harbor ULSD over the Gulf Coast.")


def fair(repo: Repo, q: FairInputs) -> Findings:
    w, page = Writer(repo), read(repo, "prices", "/prices/fair-value")
    if not page.get("available") or not page.get("now"):
        raise CannotAnswer(page.get("reason") or "There is no fair value for this date.", ["How wide is the New York Harbor ULSD premium over the Gulf Coast?"])
    now = page.get("now")
    fig = lambda label, field, cls=DataClass.ESTIMATED: page.figure(w, f"New York Harbor ULSD over the Gulf Coast, {label}", field, "c/gal", cls, period=now.report_week, freq="W")
    value, last, gap = fig("fair value", "now.fair.value"), fig("last spread", "now.last.value", DataClass.DERIVED), fig("gap to fair value", "now.gap")
    low, high = fig("low end of the 80% range", "now.low80"), fig("high end of the 80% range", "now.high80")
    inside = low.value is not None and high.value is not None and low.value <= (last.value or 0) <= high.value
    side = "in line with" if is_nil(gap) else f"{gap.size} {'above' if gap.value > 0 else 'below'}"
    w.lead(f"The premium of New York Harbor ULSD over the Gulf Coast is {side} BARREL's fair value of {value}: it was {last} on {day(now.last.period)}.")
    w.say(f"The 80% range runs from {low} to {high}, so the spread is {'inside' if inside else 'outside'} the range that past errors allow.")
    if now.held80 is not None:
        w.say(f"In the test years, that range held the spread in {page.figure(w, 'Share of the test weeks inside the 80% range of fair value', 'now.held80', '%', digits=0)} of the weeks.")
    page.quote(w, "verdict.points[0]")
    w.limits.append("In tests, this model did not beat simply assuming that the spread stays where it is. Use it as a description of normal, not as a forecast." if not page.get("verdict.beats_no_change") else "This is an estimate, not a forecast.")
    w.link("Prices", "prices", params={links.TAB: "fair"})
    w.suggestions += ["How wide is the New York Harbor ULSD premium over the Gulf Coast?", "How tight is East Coast distillate?"]
    return w.done()


# ---------------------------------------------------------------------------
# Forecasts
# ---------------------------------------------------------------------------
FORECAST_OF = {"stocks": "stocks", "demand": "product_supplied", "production": "production", "field_production": "production", "imports": "imports", "exports": "exports", "runs": "refinery_inputs", "utilization": "utilization"}
ForecastMeasure = Literal["stocks", "product_supplied", "production", "imports", "exports", "refinery_inputs", "utilization"]


class ForecastInputs(Inputs):
    product: CoreProduct
    region: MainRegion
    measure: ForecastMeasure = "stocks"
    weeks: Literal[1, 4, 8, 12] = 4
    asked: Literal["down", "up"] | None = None          # "will stocks fall?"


def fill_forecast(d: Draft) -> None:
    r = d.r
    if r.direction:
        d.put("asked", r.direction)
    said = next((FORECAST_OF[m] for m in r.measures if m in FORECAST_OF), None)
    d.put("measure", said or "stocks", "question" if said else "default")
    if not said:
        d.assume("The question did not name a figure, so this uses stocks.", "measure")
    if "CUSHING" in r.hubs and not r.regions:
        d.put("product", "CRUDE")
        d.caution("BARREL has no forecast for Cushing alone. This covers the Midwest, which holds Cushing.", "region")
    elif said in {"refinery_inputs", "utilization"} or "field_production" in r.measures:
        d.put("product", "CRUDE")
    else:
        d.product(what="The weekly forecast")
    if r.has("chance") and any(s.unit == "MMbbl" for s in r.sizes):
        d.caution("BARREL gives a range for each week ahead, not the chance of one level. Set your level beside the range.")
    d.region(MAIN_REGIONS, default="US" if said in {"product_supplied", "exports", "refinery_inputs", "utilization"} else None, what="The weekly forecast")
    ahead = r.ahead_weeks
    latest = d.repo.latest_period("W")
    if ahead is None and r.period and (end := coming(r.period, latest.date()).end) > latest.date():
        ahead = max(1, round((pd.Timestamp(end) - latest).days / 7))
    if ahead is None:
        ahead = 1 if r.has("next_week") else 4 if r.has("next_month") else None
    if ahead is None:
        d.put("weeks", 4, "default")
        d.assume("The question did not say how far ahead, so this looks four weeks ahead.")
        return
    nearest = min((1, 4, 8, 12), key=lambda h: abs(h - ahead))
    d.put("weeks", nearest)
    if ahead > 12:
        d.assume("The weekly forecast ends 12 weeks ahead, so this uses 12 weeks.")
    elif nearest != ahead:
        d.assume(f"BARREL forecasts 1, 4, 8 and 12 weeks ahead, so this uses {nearest} {'week' if nearest == 1 else 'weeks'}.")


def forecast(repo: Repo, q: ForecastInputs) -> Findings:
    w, page = Writer(repo), read(repo, "forecasts", "/forecast/fan", product=q.product, region=q.region, measure=q.measure)
    if not page.get("available"):
        raise CannotAnswer(page.get("reason"), [f"Where will {market_text(q.product, q.region)} stocks be in four weeks?", f"What are {market_text(q.product, q.region)} stocks?"])
    noun = {"stocks": "stocks", "product_supplied": "implied demand", "production": "production", "imports": "imports", "exports": "exports", "refinery_inputs": "crude runs", "utilization": "refinery utilization"}[q.measure]
    name = f"{region_text(q.region)} {noun}" if q.measure in {"refinery_inputs", "utilization"} else f"{market_text(q.product, q.region)} {noun}"
    unit, field = page.get("unit"), f"points[horizon={q.weeks}]"
    p = page.get(field)

    def fig(label: str, path: str, cls: DataClass = DataClass.FORECAST, u: str = "") -> Shown:
        return page.figure(w, f"{name}, {label}", path, u or unit, cls, period=p.date, freq="W", digits=1 if (u or unit) == "%" else None)

    value, change, low, high = fig("forecast", f"{field}.value"), fig("forecast change", f"{field}.change", u="points" if unit == "%" else unit), fig("low end of the 80% range", f"{field}.low80"), fig("high end of the 80% range", f"{field}.high80")
    plural = noun in {"stocks", "imports", "exports", "crude runs"}
    moved = "no change from" if is_nil(change) else f"{change.size} {'more' if change.value > 0 else 'less'} than"
    if q.asked and not is_nil(change):
        start = f"BARREL {'expects' if (change.value > 0) == (q.asked == 'up') else 'does not expect'} a {'rise' if q.asked == 'up' else 'fall'}: it puts {name} at"
    else:
        start = f"BARREL expects {name} of"
    w.lead(f"{start} {value} in {when(p.date, 'W')}, {moved} now, with an 80% chance that {'they land' if plural else 'it lands'} between {low.bare} and {high}.")
    last = page.figure(w, name, "last", freq="W", digits=1 if unit == "%" else None)
    w.say(f"The latest report has {'them' if plural else 'it'} at {last} in {when(page.get('last.period'), 'W')}." + (f" The five-year average for the forecast week is {fig('five-year average for that week', f'{field}.normal', DataClass.DERIVED)}." if p.normal is not None else ""))
    page.quote(w, f"{field}.verdict")
    drivers = sorted((x for x in p.drivers if not is_nil(x.effect, unit)), key=lambda x: -abs(x.effect))[:3]
    if drivers:
        w.say("What moves the forecast most: " + listed([f"{x.name[0].lower() + x.name[1:]} ({page.figure(w, f'{name}, effect of {x.name.lower()}', f'{field}.drivers[id={x.id}].effect', 'points' if unit == '%' else unit, DataClass.FORECAST).signed})" for x in drivers]) + ".")
    columns = [AssistantColumn(id="date", label="Week ending", kind="date"), AssistantColumn(id="value", label="Forecast", unit=unit), AssistantColumn(id="change", label="Change from now", unit=unit, kind="change"),
               AssistantColumn(id="low80", label="80% range, low", unit=unit), AssistantColumn(id="high80", label="80% range, high", unit=unit), AssistantColumn(id="normal", label="Five-year average", unit=unit),
               AssistantColumn(id="miss", label="Average miss since 2022", unit=unit)]
    points = page.get("points")
    w.table = AssistantTable(title=f"{upper(name)}, forecast", columns=columns, source=page.source(), rows=[AssistantRow(id=str(x.horizon), cells=[
        AssistantCell(text=x.date), _num(x.value.value, f"points[horizon={x.horizon}].value.value", "FORECAST"), *[_num(getattr(x, c), f"points[horizon={x.horizon}].{c}", cls) for c, cls in
                                                                                                          (("change", "FORECAST"), ("low80", "FORECAST"), ("high80", "FORECAST"), ("normal", "DERIVED"), ("average_miss", "DERIVED"))]]) for x in points])
    history, season_low, season_high = page.get("history"), page.get("normal_low"), page.get("normal_high")
    band = AssistantBand(id="season", name="Five-year range", dates=season_low.dates, low=season_low.values, high=season_high.values) if season_low and season_high else None
    w.charts.append(AssistantFanChart(title=f"{upper(name)}, reported and forecast", unit=unit, dates=history.dates, values=history.values, season=band, source=page.source(), forecast=AssistantFan(
        dates=[x.date for x in points], median=[x.value.value for x in points], **{k: [getattr(x, k) for x in points] for k in ("low80", "high80", "low95", "high95")})))
    w.limits += [page.get("basis"), page.get("limitations[0]")]
    w.link("Forecasts, outlook", "forecasts", product=q.product, region=q.region, params={links.TAB: "outlook", links.MEASURE: q.measure if q.measure != "stocks" else "", links.AHEAD: str(q.weeks) if q.weeks != 4 else ""})
    w.suggestions += [f"What usually happens to {market_text(q.product, q.region)} stocks at this time of year?", f"How tight is {market_text(q.product, q.region)}?"]
    return w.done()


def _trained() -> str:
    """Changes when a model is trained, so an old forecast is never served from memory."""
    from ..forecasting.registry import Registry

    return str(Registry().stamp())


def _signals_trained() -> str:
    from ..analytics import signal_features

    return str(signal_features.trained())


_SIGNALS = "signals"
TOOLS = (
    Tool("tightness", "Measure tightness", "A score from 0 to 100 for how tight a market is, or the tightest markets.", "query", TightnessInputs, fill_tightness, tightness,
         needs=("barrel.analytics.tightness",), ready=_ready(_SIGNALS, "/signals/tightness", "signals"), stamp=_signals_trained, examples=("Which markets are tightest?", "How tight is East Coast distillate?")),
    Tool("alerts", "List what is unusual", "Series that are far from normal now, strongest first.", "query", AlertInputs, fill_alerts, alerts,
         needs=("barrel.analytics.anomalies",), ready=_ready(_SIGNALS, "/signals/anomalies", "signals"), stamp=_signals_trained, examples=("What looks unusual right now?",)),
    Tool("regime", "Name the market state", "The state a market is in, such as low stocks with weak outflow, and for how long.", "query", RegimeInputs, fill_regime, regime,
         needs=("barrel.analytics.regimes",), ready=_ready(_SIGNALS, "/signals/regimes", "signals"), stamp=_signals_trained, examples=("What regime is East Coast distillate in?",)),
    Tool("similar_periods", "Find similar periods", "Earlier weeks that looked most like now, and what followed them.", "history", SimilarInputs, fill_similar, similar,
         needs=("barrel.analytics.analogs",), ready=_ready(_SIGNALS, "/signals/analogs", "signals"), stamp=_signals_trained, examples=("Find historical periods similar to current conditions.",)),
    Tool("price", "Look up a price or spread", "A spot price, spread or crack with its recent moves and five-year context.", "series", PriceInputs, fill_price, price,
         needs=("barrel.analytics.pricing",), ready=_ready("prices", "/prices/detail", "prices"), examples=("What is the New York Harbor ULSD price?", "What is the 3-2-1 crack?", "What were the largest moves in the New York Harbor ULSD price since 2020?", "Compare ULSD prices in New York Harbor and Los Angeles."),
         public_examples=PUBLIC_QUESTIONS[:2]),
    Tool("price_moves", "Rank price moves", "Spot prices that moved most over the last five trading days.", "query", PriceMoveInputs, fill_price_moves, price_moves,
         needs=("barrel.analytics.pricing",), ready=_priced("/prices/board"), examples=("Which prices moved most this week?",), public_examples=PUBLIC_QUESTIONS),
    Tool("fair_value", "Compare a spread with fair value", "The New York Harbor ULSD premium against what conditions would suggest.", "query", FairInputs, fill_fair, fair,
         needs=("barrel.analytics.fairvalue",), ready=_priced("/prices/fair-value", "fair_value"), examples=("Is the New York Harbor ULSD spread rich or cheap?",), public_examples=PUBLIC_QUESTIONS),
    Tool("forecast", "Forecast a weekly figure", "Stocks, runs, imports and other weekly figures 1 to 12 weeks ahead, with ranges.", "series", ForecastInputs, fill_forecast, forecast,
         needs=("barrel.forecasting.weekly",), ready=_ready("forecasts", "/forecast/fan", "forecasts"), stamp=_trained, examples=("Where will East Coast distillate stocks be in four weeks?",)),
)

