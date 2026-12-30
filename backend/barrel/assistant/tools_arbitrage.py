"""Whether a price gap pays for the trip between two markets.

The prices screen owns the worksheet. This tool fills it with public prices and the pipeline tariff on
file, and reads the answer. A comparison of prices on one day is not a trade that anybody can execute,
and every answer says so.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import Field

from ..config import get_settings
from ..core.taxonomy import DataClass
from ..core.units import convert_price
from ..store.edition import left_out
from ..store.repo import Repo
from . import links
from .answer import AssistantCell, AssistantColumn, AssistantLineChart, AssistantRow, AssistantTable, CannotAnswer, Findings, Writer, day, listed, place_text, upper
from .endpoints import offered, read
from .phrases import is_nil
from .tool import Draft, Inputs, Tool
from .tools_markets import PUBLIC_QUESTIONS, _spot, price_name

ROUTER, SHEET, TARIFFS = "prices", "/prices/arbitrage", "/prices/arbitrage/tariffs"
Market = Literal["USGC", "NYH", "LA"]
MARKETS = {"USGC": "the Gulf Coast", "NYH": "New York Harbor", "LA": "Los Angeles"}
#: The price behind each fuel and market. EIA has no free price for the other combinations.
PRICE = {("GASOLINE", "USGC"): "GASOLINE_USGC", ("GASOLINE", "NYH"): "GASOLINE_NYH", ("GASOLINE", "LA"): "GASOLINE_LA", ("ULSD", "USGC"): "ULSD_USGC", ("ULSD", "NYH"): "ULSD_NYH", ("ULSD", "LA"): "DIESEL_LA"}
FUEL = {"GASOLINE": "gasoline", "ULSD": "ULSD"}
_FUEL_OF = {**dict.fromkeys(("GASOLINE", "GASOLINE_FIN", "GASOLINE_BC", "RBOB", "CBOB", "GASOLINE_RFG", "GASOLINE_CONV"), "GASOLINE"), **dict.fromkeys(("DISTILLATE", "ULSD", "DIST_LS", "DIST_HS"), "ULSD")}
CENTS = "c/gal"


class ArbitrageInputs(Inputs):
    product: Literal["GASOLINE", "ULSD"] = "ULSD"
    origin: Market = "USGC"
    destination: Market = "NYH"
    freight: Annotated[float, Field(ge=0, le=1000)] | None = None           # c/gal, from the question
    look_for: Literal["margin", "freight", "often"] = "margin"              # the margin, the freight that leaves none, or how often there was one


def fill_arbitrage(d: Draft) -> None:
    r = d.r
    fuel = next((_FUEL_OF[p] for p in r.products if p in _FUEL_OF), None)
    if r.products and not fuel:
        raise CannotAnswer("EIA has free prices in two places only for gasoline and diesel, so BARREL cannot work out that arb.", ["Is the ULSD arb from the Gulf Coast to New York Harbor open?"])
    if pressed := d.chosen("product", tuple(FUEL)):
        d.put("product", pressed, "choice")
    elif fuel:
        d.put("product", fuel)
    elif before := {"GASOLINE": "GASOLINE", "DISTILLATE": "ULSD", "ULSD": "ULSD"}.get(d.context.previous.get("product") or d.context.product or ""):
        d.put("product", before, "previous" if d.context.previous.get("product") else "screen")
    else:
        d.put("product", "ULSD", "default")
        d.assume("The question did not name a product, so this uses ULSD.", "product")
        d.ask("product", "Another product?", [("GASOLINE", "Gasoline")], required=False)
    ends = {name: _spot(None, end[1]) if end and end[0] == "region" else None for name, end in (("origin", r.origin), ("destination", r.destination))}
    for name, end in (("origin", r.origin), ("destination", r.destination)):
        if end and not ends[name]:
            where = place_text(end[1]) if end[0] == "region" else end[1]
            raise CannotAnswer(f"EIA has no free spot price for {where}, so BARREL cannot compare that trip.", ["Is the ULSD arb from the Gulf Coast to New York Harbor open?", "What is the cheapest way to bring ULSD to New York Harbor?"])
    named = [m for m in dict.fromkeys([*(_spot(h, None) for h in r.hubs), *(_spot(None, x) for x in r.regions)]) if m]
    if not any(ends.values()) and named:
        far = next((m for m in named if m != "USGC"), "NYH")
        ends = {"origin": next((m for m in named if m != far), "USGC"), "destination": far}
    origin, destination = ends["origin"], ends["destination"]
    if origin and not destination:
        destination = next((m for m in named if m != origin), "NYH" if origin != "NYH" else "USGC")
    if destination and not origin:
        origin = next((m for m in named if m != destination), "USGC" if destination != "USGC" else "NYH")
    if origin and destination:
        d.put("origin", origin)
        d.put("destination", destination)
        d.covers |= set(r.regions)
    else:
        d.put("origin", "USGC", "default")
        d.put("destination", "NYH", "default")
        d.assume("The question did not name a trip, so this uses the Gulf Coast to New York Harbor.", "destination")
    if r.has("break_even"):
        d.put("look_for", "freight")
    elif r.has("accurate") and r.has("it"):
        d.put("look_for", "often")
    if money := next((s for s in r.sizes if s.unit in {"c/gal", "$/gal", "$/bbl"}), None):
        d.put("freight", round(float(convert_price(money.value, money.unit, CENTS)), 6))


def arbitrage(repo: Repo, q: ArbitrageInputs) -> Findings:
    if q.origin == q.destination:
        raise CannotAnswer("An arb needs two different places.", ["Is the ULSD arb from the Gulf Coast to New York Harbor open?"])
    w, here, there = Writer(repo), PRICE[(q.product, q.origin)], PRICE[(q.product, q.destination)]
    on_file = read(repo, ROUTER, TARIFFS, origin=here, destination=there)
    fits = {"GASOLINE": "GASOLINE", "ULSD": "DISTILLATE"}[q.product]
    tariff = next((t for t in on_file.get("tariffs") if t.fits and fits in t.products), None)
    body: dict[str, Any] = {"origin": {"series": here}, "destination": {"series": there}, **({"route": tariff.route} if tariff else {}), **({"freight": {"value": q.freight, "unit": CENTS}} if q.freight is not None else {})}
    page = read(repo, ROUTER, SHEET, body=body)
    x = page.data
    line = lambda id, label, cls=DataClass.SCENARIO: page.figure(w, label, f"lines[id={id}].value.cents", CENTS, cls, period=x.loading_date, freq="D")
    margin = page.figure(w, f"Margin on {FUEL[q.product]} from {MARKETS[q.origin]} to {MARKETS[q.destination]}", "margin.cents", CENTS, DataClass.SCENARIO, period=x.loading_date, freq="D")
    gap = w.work("Price gap between the two places", "difference", [line("destination", upper(price_name(there)), DataClass.REPORTED), line("origin", upper(price_name(here)), DataClass.REPORTED)], CENTS, "Destination price minus origin price")
    trip = f"{FUEL[q.product]} from {MARKETS[q.origin]} to {MARKETS[q.destination]}"
    costs = [name for name, there_is in (("the pipeline tariff on file", tariff), ("interest for the days on the way", tariff), ("your freight", q.freight is not None)) if there_is]
    if not costs:
        w.lead(f"BARREL has no tariff or freight on file for {trip}{' on that date' if repo.as_of is not None else ''}. The price gap is {gap}, so the arb is open only if every cost stays below that.")
    elif q.look_for == "often" and x.history:
        share = page.figure(w, "Share of days with a margin above zero", "history.share_positive", "%", DataClass.DERIVED, digits=0)
        w.lead(f"With today's costs, the arb of {trip} was open on {share} of the days of the last five years.")
    elif q.look_for == "freight" and x.break_even.freight.cents is not None and x.break_even.freight.cents > 0:
        most = page.figure(w, "Highest freight that leaves no loss", "break_even.freight.cents", CENTS, DataClass.SCENARIO, period=x.loading_date, freq="D")
        w.lead(f"Freight of up to {most} would leave no loss on {trip}, at spot prices of {day(x.loading_date)}" + (" and after the pipeline tariff on file." if tariff else "."))
    elif q.look_for == "freight":
        w.lead(f"No freight rate makes {trip} pay at spot prices of {day(x.loading_date)}: it would lose {margin.size} after {listed(costs)}.")
    elif margin.value > 0 and not is_nil(margin):
        w.lead(f"On paper, yes. At spot prices of {day(x.loading_date)}, {trip} would leave {margin} after {listed(costs)}.")
    else:
        w.lead(f"No. At spot prices of {day(x.loading_date)}, {trip} would lose {margin.size} after {listed(costs)}.")
    if costs:
        paid = [line(id, label) for id, label in (("tariff", "Pipeline tariff"), ("interest", "Interest on the way"), ("freight", "Freight")) if page.get(f"lines[id={id}].value.cents")]
        w.say(f"The price gap is {gap}. {listed([f'{p.figure.label} takes {p}' if i == 0 else f'{p.figure.label.lower()} {p}' for i, p in enumerate(paid)])}." if paid else f"The price gap is {gap}.")
    page.quote(w, "statement")
    page.quote(w, "break_even.text")
    if x.risk:
        page.quote(w, "risk.text")
    if x.history:
        page.quote(w, "history.text")
    for i in range(min(2, len(x.warnings))):
        page.quote(w, f"warnings[{i}]")
    cell = lambda n, f: AssistantCell(value=getattr(n.value, f), data_class=n.data_class, field=f"lines[id={n.id}].value.{f}")
    shown = [n for n in x.lines if n.entered or n.kind != "cost"]
    w.table = AssistantTable(title=f"{upper(trip)}, {day(x.loading_date)}", source=page.source(), note="Costs that nobody entered count as zero. The worksheet on the prices screen takes your own.", columns=[
        AssistantColumn(id="line", label="Line", kind="text"), AssistantColumn(id="cents", label="Cents a gallon", unit=CENTS), AssistantColumn(id="bbl", label="Dollars a barrel", unit="$/bbl"), AssistantColumn(id="source", label="From", kind="text")],
        rows=[AssistantRow(id=n.id, cells=[AssistantCell(text=n.label), cell(n, "cents"), cell(n, "bbl"), AssistantCell(text=n.source)]) for n in shown])
    if x.history:
        w.charts.append(AssistantLineChart(title=f"Margin with the same costs, five years: {trip}", unit=x.history.line.unit, lines=[x.history.line], source=page.source("history.line")))
    counted = {"freight", *(["losses"] if tariff.loss_charge else [])} if tariff else set()         # a pipeline tariff is the freight, and some hold a charge for losses
    if missing := [name for name in x.not_entered if name not in counted]:
        w.assumptions.append(f"This leaves out {listed(missing)}, because nobody entered them and most have no public price.")
    w.limits += [t for t in x.limitations if t.startswith(("The result leaves out", "The prices are for the grades"))]
    if tariff:
        for s in tariff.sources[:2]:
            w.refer(f"{s.publisher}, {s.title}", url=s.url)
        w.limits.append(f"{on_file.get('note').split('. ')[-2]}." if on_file.get("note").count(". ") > 1 else "A tariff does not mean that the pipeline has room for your barrels.")
    entered = [f"freight-{q.freight:g}c" if q.freight is not None else "", f"pipe-{tariff.route}" if tariff else ""]        # the worksheet then holds the same costs
    w.link("Prices, arbitrage", "prices", params={links.TAB: "arbitrage", links.FROM: here, links.TO: there, links.DEAL: "_".join(x for x in entered if x)})
    w.suggestions += [f"What is the cheapest way to bring {FUEL[q.product]} to New York Harbor?", "Is the ULSD arb from the Gulf Coast to New York Harbor open?" if q.product != "ULSD" else "Is the gasoline arb from the Gulf Coast to New York Harbor open?", "What does arbitrage mean?"]
    return w.done()


def _ready() -> str | None:
    if get_settings().public:
        return f"{left_out()} An arbitrage compares two of them. On the prices screen you can type both, and BARREL works out the trip."
    return None if offered(ROUTER, SHEET, "POST") and offered(ROUTER, TARIFFS) else "The arbitrage worksheet is not available."


TOOLS = (
    Tool("arbitrage", "Test an arbitrage", "Whether the price gap between two markets covers the pipeline tariff on file and your freight, with the break-even and how often it has.", "scenario", ArbitrageInputs, fill_arbitrage, arbitrage,
         needs=("barrel.analytics.arbitrage",), ready=_ready, public_examples=("What is the cheapest way to bring ULSD to New York Harbor?", *PUBLIC_QUESTIONS[:2]),
         examples=("Is the ULSD arb from the Gulf Coast to New York Harbor open?", "What freight makes the gasoline arb from the Gulf Coast to New York work?")),
)
__all__ = ["TOOLS"]
