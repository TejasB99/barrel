"""What the market can do about a shortage.

A lever moves one flow in the helpful direction: more imports, more from another region, higher
refinery runs, fewer exports, or lower demand. It starts after a delay, builds up, and never goes
past a limit. It works only while stocks are below baseline, so it can close a gap but it never
overshoots.

Two things hold back a lever whose size the user leaves to BARREL. Both come from history.

* **Its limit** is half of the distance between the baseline flow and the most helpful month of the
  last five years at the same time of year. This is a cautious reading of what the market has done
  before. It is not a measured capacity. Fuels that share a route also share its room, and refineries
  in another region can help only as far as the route between the two regions can take the product.
* **Its pace.** Nobody charters a tanker for a gap of 50,000 barrels. All levers together close only
  a part of the gap on each day, at the speed at which extra supply has answered past losses. The
  larger the gap, the more they bring. ``evidence.pace`` measures that speed.

A lever with a size of the user's own works at that size until the gap is closed.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from ..analytics.lineage import series_ref
from ..core.taxonomy import PADDS, DataClass
from . import evidence as E
from .baseline import SHARE_A_ROUTE, Baseline
from .shocks import FUEL, FUELS, PLACE, P, R, Context, MarketResponse, area_name, show

SMALLEST = 10.0                 # kb/d. Less room than this is not worth a line on screen
MAX_CELLS = 5                   # suggest responses for the largest shortages only
DEMAND_PCT = (0.5, 1.0, 3.0)
PACE, PACE_DAYS = "response.pace", 30
USUAL_PACE = (25.0, 50.0, 75.0)     # %, where the data is too short to measure it
Cell = tuple[str, str]          # region, product

#: Days before the first extra barrel arrives, and days to build up to the limit: low, central, high.
#: Sea days come from ``data/reference/logistics.json``: 3,391 nautical miles from Rotterdam to New York, and 5,229 from Ulsan to Los Angeles.
TIMING = {
    "imports": ((14, 21, 35), (7, 14, 21), "BARREL's assumption: about ten days to arrange a cargo, then about 11 days at sea, as from Rotterdam to New York. From eastern Canada it can be sooner."),
    "receipts": ((7, 12, 20), (3, 7, 14), "BARREL's assumption: time to nominate and ship barrels by pipeline or barge."),
    "runs": ((3, 7, 14), (3, 7, 14), "BARREL's assumption: time to buy crude and change the operating plan."),
    "exports": ((3, 7, 14), (3, 7, 14), "BARREL's assumption: cargoes already sold usually load as planned, so a cut takes time."),
    "demand": ((3, 7, 14), (3, 7, 14), "BARREL's assumption: buyers need time to react."),
}
#: Where a response takes another time in one region.
ELSEWHERE = {("imports", "P5"): ((21, 28, 42), (7, 14, 21), "BARREL's assumption: about ten days to arrange a cargo, then about 17 days at sea, as from South Korea to Los Angeles.")}


@dataclass
class Lever:
    """A response, ready for the engine. Assumption ids stand in for the numbers."""

    id: str
    type: str
    region: str                     # where the shortage is
    product: str
    partner: str | None             # the region that gives up barrels or runs harder
    less: bool                      # the short region ships less out, instead of receiving more
    waits: list[tuple]              # flows that no shock may still hold down when its delay begins, as the engine names them
    days: int                       # longest run, from its first day at work
    delay: str
    ramp: str
    limit: str
    label: str
    told: bool = False              # the user gave the size, so the pace does not hold it back
    route: str | None = None        # runs in another region: the most product that can move, or stay, between the two
    yields: dict[str, str] = field(default_factory=dict)        # runs only: product -> yield assumption
    room: "Room | None" = None


# ---------------------------------------------------------------------------
# How much room history suggests
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Room:
    """How far a flow could still move, judged by the last five years. In kb/d."""

    now: float                      # average baseline flow over the days that ``Context.look`` counts
    best: float                     # the most helpful month at this time of year (for runs, the best four weeks at any time)
    size: float                     # the distance between them, or zero
    less: bool = False
    partner: str | None = None
    route: tuple[float, float] | None = None        # where the other fuels leave less room than that: what all fuels move on this route in the baseline, and the most they have moved


def ships_out(base: Baseline, region: str, product: str, partner: str, days: int) -> bool:
    """Does ``region`` send more to ``partner`` than it gets?"""
    flow = base.corridor(days)[:, :, :, P[product]]
    return flow[:, R[region], R[partner]].mean() > flow[:, R[partner], R[region]].mean()


def room(base: Baseline, kind: str, region: str, product: str, partner: str | None, days: int) -> Room:
    r, p = R[region], P[product]
    if kind == "imports":
        now, best = base.flow("imports", days)[:, r, p].mean(), base.most(base.highest["imports"], days)[r, p]
    elif kind == "exports":
        now, best = base.flow("exports", days)[:, r, p].mean(), base.least(base.lowest["exports"], days)[r, p]
    elif kind == "receipts":
        less = ships_out(base, region, product, partner, days)
        o, d = (r, R[partner]) if less else (R[partner], r)
        moves = base.corridor(days)[:, o, d].mean(axis=0)
        now, best = moves[p], (base.least(base.corridor_lowest, days) if less else base.most(base.corridor_highest, days))[o, d, p]
        size, route = max(now - best if less else best - now, 0.0), None
        if not less and product != "CRUDE":                             # gasoline, distillate and jet fuel share the pipelines and the vessels
            together, most = float(moves[SHARE_A_ROUTE].sum()), float(base.most(base.route_highest, days)[o, d])
            if most - together < size:
                size, route = max(most - together, 0.0), (together, most)
        return Room(float(now), float(best), float(size), less, partner, route)
    elif kind == "runs":
        u = base.utilization.loc[partner or region]
        now, best = (0.0, 0.0) if pd.isna(u["now"]) or pd.isna(u["best"]) else (u["now"] * u["capacity"] / 100, u["best"] * u["capacity"] / 100)
    else:
        now = base.flow("product_supplied", days)[:, r, p].mean()
        best = now * (1 - DEMAND_PCT[2] / 100)
    size = now - best if kind in {"exports", "demand"} else best - now
    return Room(float(now), float(best), float(max(size, 0.0)), partner=partner)


def best_partner(base: Baseline, region: str, product: str, days: int, short: dict[Cell, float], less: bool | None = None) -> Room | None:
    """The region that could help most, leaving out regions that are short of the same product or have none to spare.

    A region helps when it sends more (``less`` is False) or when it gets less from here (``less`` is True). If the
    caller does not say which, BARREL prefers a region that sends more.
    """
    worst = 0.25 * short.get((region, product), 0.0)
    options = [room(base, "receipts", region, product, o, days) for o in PADDS if o != region and short.get((o, product), 0.0) <= worst]
    able = lambda x: min(x.size, tank_rate(base, x.partner, product))
    options = [x for x in options if able(x) > SMALLEST and less in {None, x.less}]
    return max(options, key=lambda x: (not x.less, able(x)), default=None)


def tank_rate(base: Baseline, region: str, product: str) -> float:
    """What a region could take from its tanks each day for a month and still stay above the lowest level on record at its own low point of the year ahead, in kb/d. The engine keeps to the same limit."""
    return max(float(base.stocks[:, R[region], P[product]].min() - base.floor[R[region], P[product]]), 0.0) * 1000 / 30


def best_runner(ctx: Context, region: str, product: str, short: dict[Cell, float]) -> Room | None:
    """Spare refining capacity, at home if there is any. Otherwise in the region that could bring the most product here.

    Capacity counts only as far as there is crude to run and a route to carry the product. A region that is short of the same
    product needs its own.
    """
    base, days = ctx.base, ctx.look
    home = room(base, "runs", region, product, None, days)
    if home.size > SMALLEST and (region, "CRUDE") not in short and tank_rate(base, region, "CRUDE") > SMALLEST:
        return home
    options, worst = [], 0.25 * short.get((region, product), 0.0)
    for other in (o for o in PADDS if o != region and (o, "CRUDE") not in short and short.get((o, product), 0.0) <= worst):
        spare, route = room(base, "runs", region, product, other, days), room(base, "receipts", region, product, other, days)
        if route.now > SMALLEST:
            made = min(spare.size, tank_rate(base, other, "CRUDE")) * E.yields(ctx.repo, other, *ctx.period).fuels[product].mean / 100
            options.append((min(made, route.size), spare))
    most, runner = max(options, key=lambda x: x[0], default=(0.0, None))
    return runner if most > SMALLEST else None


# ---------------------------------------------------------------------------
# Suggestions
# ---------------------------------------------------------------------------
def suggest(ctx: Context, short: dict[Cell, float], dry: set[Cell]) -> list[MarketResponse]:
    """Cautious responses for the largest shortages.

    ``short`` maps each cell to its largest gap in MMbbl with no response, and ``dry`` holds the cells where demand would
    go unmet. Shipping less to a neighbour only moves a shortage, so the user decides. A region whose tanks run dry has
    no choice, and there BARREL switches it on. The same goes for a cut in exports where history speaks against it.
    """
    out: list[MarketResponse] = []
    running: set[str] = set()                                               # spare capacity can answer only one shortage
    cells = sorted((c for c, gap in short.items() if gap > 0.05), key=lambda c: -short[c])[:MAX_CELLS]
    for region, product in cells:
        def add(kind: str, partner: str | None = None, enabled: bool = True, id: str = "") -> None:
            out.append(MarketResponse(id=f"{id or kind}-{region}-{product}".lower(), type=kind, region=region, product=product, partner=partner, enabled=enabled))

        for kind in ("exports", "imports"):
            if room(ctx.base, kind, region, product, None, ctx.look).size > SMALLEST:
                add(kind, enabled=kind == "imports" or not _why_not(ctx, region, product))
        if sender := best_partner(ctx.base, region, product, ctx.look, short, less=False):
            add("receipts", sender.partner)
        if saver := best_partner(ctx.base, region, product, ctx.look, short, less=True):
            add("receipts", saver.partner, enabled=(region, product) in dry, id="ship-less")
        if product != "CRUDE":
            runner = best_runner(ctx, region, product, short)
            if runner and (runner.partner or region) not in running:
                running.add(runner.partner or region)
                add("runs", runner.partner)
            add("demand", enabled=False)
    for region in PADDS:                                                    # plants that run harder draw their crude from tanks first, and then buy more
        if region in running and (region, "CRUDE") not in cells and room(ctx.base, "imports", region, "CRUDE", None, ctx.look).size > SMALLEST:
            out.append(MarketResponse(id=f"imports-{region}-crude".lower(), type="imports", region=region, product="CRUDE"))
    return out


def _why_not(ctx: Context, region: str, product: str) -> str:
    """Why BARREL does not suggest a cut in exports by itself, or an empty text if nothing speaks against it. A region whose tanks run dry has no choice."""
    if (region, product) in ctx.dry:
        return ""
    if (region, product) in ctx.pulled:
        return "Higher exports cause this shortage. After past jumps they stayed high, so BARREL does not switch a cut on by itself. "
    if region in ctx.sharing and product in FUELS:
        return "Buyers abroad take their part of the lost refinery output already, so BARREL does not switch a further cut on by itself. "
    return ""


# ---------------------------------------------------------------------------
# From a response to a lever
# ---------------------------------------------------------------------------
def compile_response(r: MarketResponse, ctx: Context) -> Lever:
    """Record what the response assumes."""
    base, region, product = ctx.base, r.region, r.product
    if r.type == "receipts" and r.partner is None:
        found = best_partner(base, region, product, ctx.look, {})
        if found is None:
            raise ValueError(f"No region ships {FUEL[product]} to {PLACE[region]}. Choose the other region for this response.")
        r = r.model_copy(update={"partner": found.partner})
    if r.partner == region:
        if r.type == "receipts":
            raise ValueError("More from another region needs two different regions.")
        r = r.model_copy(update={"partner": None})
    if product == "CRUDE" and r.type in {"runs", "demand"}:
        raise ValueError(f"{'Higher refinery runs use' if r.type == 'runs' else 'Demand for crude is refinery runs, so lower demand means less'} crude. Choose a product instead.")
    partner = r.partner if r.type in {"receipts", "runs"} else None
    space = room(base, r.type, region, product, partner, ctx.look)
    less = space.less if r.type == "receipts" else bool(partner) and ships_out(base, region, product, partner, ctx.look)
    label = _label(r.type, region, product, partner, less)

    waits = [] if r.delay_days is not None else _own_flows(r.type, region, product, partner, less)      # a flow that a shock holds down cannot also rise
    delay, ramp, why = ELSEWHERE.get((r.type, region), TIMING[r.type])
    add = ctx.book.add
    key = f"response.{r.id}"
    given = "You set this. BARREL tests half as much and half as much again."
    if r.delay_days is None:
        delay_id = add(f"{key}.delay", f"{label}: starts after", "days", delay[1], delay[0], delay[2], cls=DataClass.SCENARIO, group="response", basis=why)
    else:
        delay_id = add(f"{key}.delay", f"{label}: starts after", "days", r.delay_days, 0.5 * r.delay_days, 1.5 * r.delay_days, cls=DataClass.SCENARIO, group="response", basis=given)
    if r.ramp_days is None:
        ramp_id = add(f"{key}.ramp", f"{label}: days to full size", "days", ramp[1], ramp[0], ramp[2], cls=DataClass.SCENARIO, group="response", basis="BARREL's assumption: the change builds up over one to three weeks.")
    else:
        ramp_id = add(f"{key}.ramp", f"{label}: days to full size", "days", r.ramp_days, 0.5 * r.ramp_days, 1.5 * r.ramp_days, cls=DataClass.SCENARIO, group="response", basis=given)
    if r.limit_kbd is None:
        add_pace(ctx)
        low, central, high, basis, refs = _default_limit(ctx, r.type, region, product, partner, space)
        if central < 0.05:
            ctx.warn(f"{label}: the baseline is already at its best level of the last five years{'' if r.type == 'runs' else ' for this time of year'}, so BARREL sees no room for this response. Enter a size to test one.")
        limit_id = add(f"{key}.limit", f"{label}: largest size", "kb/d", central, low, high, cls=DataClass.ESTIMATED if r.type != "demand" else DataClass.SCENARIO, group="response", basis=basis, refs=refs)
    else:
        limit_id = add(f"{key}.limit", f"{label}: largest size", "kb/d", r.limit_kbd, 0.5 * r.limit_kbd, 1.5 * r.limit_kbd, cls=DataClass.SCENARIO, group="response", basis=given)
        if r.type != "demand" and r.limit_kbd > space.size + SMALLEST:
            ctx.warn(f"{label}: you allow {show(round(r.limit_kbd))} kb/d. History supports about {show(round(space.size))} kb/d more than the baseline.")
    yields = ctx.yields(partner or region) if r.type == "runs" else {}
    if r.type == "demand" and product == "GASOLINE":
        ctx.ethanol(region)
    route = None
    if r.type == "runs" and partner:
        low, central, high, basis, _ = _default_limit(ctx, "receipts", region, product, partner, room(base, "receipts", region, product, partner, ctx.look))
        way = f"from {PLACE[region]} to {PLACE[partner]}" if less else f"from {PLACE[partner]} to {PLACE[region]}"
        route = add(f"{key}.route", f"{label}: room on the route", "kb/d", central, low, high, cls=DataClass.ESTIMATED, group="response", basis=f"{FUEL[product].capitalize()} {way}. {basis}")
    return Lever(r.id, r.type, region, product, partner, less, waits, r.max_days or ctx.days, delay_id, ramp_id, limit_id, label, r.limit_kbd is not None, route, yields, space)


def add_pace(ctx: Context) -> str:
    """How much of a gap the responses of BARREL's own size close within a month, all of them together."""
    found = E.pace(ctx.repo)
    if found is None:
        (low, central, high), basis = USUAL_PACE, "BARREL's assumption: about half of a gap closes in a month. The data for this date is too short to measure it."
    else:
        low, central, high = found.low, found.central, found.high
        basis = (f"Measured on {found.months} months since {E.PACE_FROM} in {found.markets} markets (five regions, three fuels). In the month after a loss, higher output, imports and receipts and lower exports made up {central:.0f}% of it in the median market. "
                 f"The range leaves out the slowest and the fastest tenth of these markets.")
    return ctx.book.add(PACE, "Part of a gap that suggested responses close in a month", "%", central, low, high, cls=DataClass.ESTIMATED if found else DataClass.SCENARIO, group="response", bounds=(1, 100),
                        basis=f"{basis} At 100%, every response runs at its largest size until the gap is closed. A response whose size you enter does so at any pace.")


def usual_limit(ctx: Context, x: Lever) -> float:
    """The largest size that BARREL would use if the user gave none, in kb/d."""
    return float(_default_limit(ctx, x.type, x.region, x.product, x.partner, x.room)[1])


def _own_flows(kind: str, region: str, product: str, partner: str | None, less: bool) -> list[tuple]:
    """The baseline flows a lever moves, as the engine names them."""
    if kind == "receipts":
        return [("corridor", region, partner, product) if less else ("corridor", partner, region, product)]
    return [("runs", partner or region)] if kind == "runs" else [(kind, region, product)]


def _label(kind: str, region: str, product: str, partner: str | None, less: bool) -> str:
    fuel, area = FUEL[product], area_name(region)
    if kind == "receipts":
        return f"Less {fuel} from {PLACE[region]} to {PLACE[partner]}" if less else f"More {fuel} from {PLACE[partner]} to {PLACE[region]}"
    if kind == "runs":
        if partner and less:
            return f"Higher {area_name(partner)} refinery runs, so that {PLACE[region]} ships less {fuel} there"
        return f"Higher {area_name(partner)} refinery runs, to send more {fuel} to {PLACE[region]}" if partner else f"Higher {area} refinery runs, for {fuel}"
    return {"imports": f"More {area} {fuel} imports", "exports": f"Fewer {area} {fuel} exports", "demand": f"Lower {area} {fuel} demand"}[kind]


def _default_limit(ctx: Context, kind: str, region: str, product: str, partner: str | None, space: Room) -> tuple[float, float, float, str, tuple[str, ...]]:
    if kind == "demand":
        low, central, high = (space.now * x / 100 for x in DEMAND_PCT)
        return low, central, high, "BARREL's assumption: 1% less demand, in a range from 0.5% to 3%. No public series measures how demand answers a shortage, so this response is off until you switch it on.", ()
    low, central, high = 0.25 * space.size, 0.5 * space.size, space.size
    if kind == "runs":
        u = ctx.base.utilization.loc[partner or region]
        where = area_name(partner or region)
        refs = tuple(series_ref(f"{u['freq']}.{line}.CRUDE.{partner or region}", u["through"]) for line in ("utilization", "capacity_operable")) if space.now else ()
        return low, central, high, (f"Half of the spare capacity that the last five years suggest. {where} refineries took in {show(round(space.now))} kb/d over the latest four weeks, {space.now / u['capacity'] * 100 if space.now else 0:.0f}% of their capacity, and "
                                    f"at most {show(round(space.best))} kb/d in any four weeks of the last five years. The range runs from a quarter of that room to all of it. The size is crude throughput."), refs
    word = "lowest" if kind == "exports" or space.less else "highest"
    basis = (f"Half of the room that the last five years suggest. The baseline averages {show(round(space.now))} kb/d over the {ctx.look} days from the first shock, and the {word} month at this time of year was {show(round(space.best))} kb/d. ")
    if space.route:
        basis += f"But all fuels share this route. Together they move {show(round(space.route[0]))} kb/d in the baseline, and at most {show(round(space.route[1]))} kb/d in a month at this time of year, so the room is {show(round(space.size))} kb/d. "
    return low, central, high, f"{_why_not(ctx, region, product) if kind == 'exports' else ''}{basis}The range runs from a quarter of that room to all of it.", ()
