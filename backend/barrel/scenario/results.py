"""Turns a finished run into everything the screen shows.

The screen draws what it gets and calculates nothing: stock paths with bands, a matrix of
regions and products, balance tables, corridors, assumptions, a sensitivity ranking, plain
sentences, and a compact block for the rest of the application.

Every sentence says what happens in the scenario. None of them says what will happen.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from ..analytics import balances as B
from ..core.taxonomy import CORE_PRODUCTS, PADDS, PRODUCTS, REGIONS, DataClass, region_name
from ..store.repo import Repo
from . import evidence as E
from .baseline import LINES, Baseline, once
from .engine import BASELINE_ERROR, EXPORTS_FIRST, PASSED, PASSED_AFTER, Run, flow_name, line_changes, moves_of, path_errors
from .evidence import plain_date
from .responses import best_partner, best_runner, compile_response, room, usual_limit
from .shocks import FUEL, FUELS, PLACE, SHOCK_NAMES, Book, Cases, Context, Move, P, R, area_name, back_after, cuts_refining, describe, show, show_exact

AREAS = (*PADDS, "US")
SMALL = 0.0005                  # MMbbl. Half a thousand barrels is no change
TINY = 0.005                    # MMbbl. Less than this prints as 0.00
RECOVERED = 0.05                # MMbbl. Closer to baseline than this counts as recovered
REPLACE_DAYS = 30
BAND = (10, 90)


# ---------------------------------------------------------------------------
# One region and product
# ---------------------------------------------------------------------------
@dataclass
class View:
    """One region and product over the whole horizon. Arrays start on the day of the latest report."""

    region: str
    product: str
    level: np.ndarray               # baseline stocks, MMbbl
    gap: np.ndarray                 # change from baseline with responses
    quiet: np.ndarray               # change from baseline with no response
    unmet: np.ndarray               # kb/d by day, with day 0 empty
    unmet_quiet: np.ndarray
    demand: np.ndarray              # what cover is measured against, kb/d
    demand_then: np.ndarray         # the same in the scenario
    normal: dict[str, np.ndarray]
    low: np.ndarray                 # 80% band for the level
    high: np.ndarray
    gap_low: np.ndarray             # 80% band for the change
    gap_high: np.ndarray
    alone: np.ndarray | None        # change in each one-at-a-time case [day, case]

    @property
    def changed(self) -> bool:
        return bool(max(np.abs(self.gap).max(), np.abs(self.quiet).max()) > SMALL)

    @property
    def short(self) -> bool:
        """Is this mainly a shortage? If not, the scenario leaves this region with more."""
        return bool(-self.gap.min() >= self.gap.max() or self.gap.min() < -RECOVERED)

    @property
    def turn(self) -> int:
        """The day of the largest shortfall, or of the largest gain if there is no shortfall."""
        return int(self.gap.argmin() if self.short else self.gap.argmax())

    def extreme(self, paths: np.ndarray) -> np.ndarray:
        """The same measure as the largest gap, for other cases [day, case]."""
        return paths.min(axis=0) if self.short else paths.max(axis=0)


def _over_horizon(run: Run, tail: np.ndarray) -> np.ndarray:
    """Put zeros in front of an array that starts at the first shock."""
    return np.concatenate([np.zeros((run.offset, *tail.shape[1:])), tail])


def baseline_band(repo: Repo, whole: Baseline, days: int, weight: float = 1.0, floor: np.ndarray | None = None) -> np.ndarray:
    """The 80% band around the baseline from its own past errors: [low or high, day, region or US, product].

    With ``floor`` [region, product], no past error takes a region below its lowest possible stocks, as in the scenario itself.
    """
    def work() -> np.ndarray:
        level, errors = whole.stocks[: days + 1], np.moveaxis(whole.past_errors(days), 1, 0)        # [week, episode, region, product]
        if not errors.shape[1]:
            return np.full((2, days + 1, len(AREAS), len(CORE_PRODUCTS)), np.nan)
        paths = level[:, None] - weight * whole.by_day(errors, days)
        if floor is not None:
            paths = np.maximum(paths, np.minimum(level, floor)[:, None])
        return np.percentile(_with_us(paths), BAND, axis=1)

    return once(repo, "baseline band", (tuple(sorted(m.version for m in whole.models.values()))[:1], days, weight, None if floor is None else floor.tobytes()), work, keep=8)


def _with_us(a: np.ndarray) -> np.ndarray:
    """Add the US as a sixth region. The region axis is the second to last."""
    return np.concatenate([a, a.sum(axis=-2, keepdims=True)], axis=-2)


def views(repo: Repo, run: Run) -> dict[tuple[str, str], View]:
    whole, days, offset = run.whole, run.scenario.horizon_days, run.offset
    level, floor = _with_us(whole.stocks[: days + 1]), whole.floor.copy()
    for r, p in run.main.ledger.cells:
        floor[r, p] = run.ctx.book.items[f"floor.{PADDS[r]}.{CORE_PRODUCTS[p]}"].central
    band = baseline_band(repo, whole, days, run.ctx.book.items[BASELINE_ERROR].central, floor)
    lines = line_changes(run.main, run.days)
    basis = {p: "refinery_inputs" if p == "CRUDE" else "product_supplied" for p in CORE_PRODUCTS}
    out = {}
    for p, product in enumerate(CORE_PRODUCTS):
        demand = whole.flow(basis[product], days)[:, :, p]
        change = lines.get(basis[product])
        then = demand.copy()
        if change is not None:
            then[offset:] += change[:, :, p, 0]
        for a, region in enumerate(AREAS):
            members = [i for r in (range(len(PADDS)) if region == "US" else [a]) if (i := run.cell(r, p)) is not None]
            total = lambda x: x[:, members[0]] if len(members) == 1 else x[:, members].sum(axis=1)
            main = total(run.main.gap)
            gap = _over_horizon(run, main[:, 0])
            low, high = band[:, :, a, p].copy()
            gap_low = gap_high = gap
            alone = None
            if run.many is not None and members and np.abs(main).max() > SMALL:
                first = run.cases.first_draw
                many = total(run.many.gap)
                draws, alone = many[:, first:], _over_horizon(run, many[:, 2:first])
                gap_low, gap_high = (_over_horizon(run, x) for x in np.percentile(draws, BAND, axis=1))
                if run.many.error is not None:
                    paths = level[offset:, a, p, None] + draws - total(run.many.error)[:, first:]
                    if region == "US" and (rest := [(r, p) for r in range(len(PADDS)) if run.cell(r, p) is None]):
                        paths = paths - path_errors(run.base, run.cases, run.days, rest).sum(axis=1)        # the baseline can be wrong in the other regions as well
                    low[offset:], high[offset:] = np.percentile(paths, BAND, axis=1)
            # The central case can lie at the edge of the draws, for example where stocks are at the floor. The bands always reach it.
            low, high, gap_low, gap_high = np.minimum(low, level[:, a, p] + gap), np.maximum(high, level[:, a, p] + gap), np.minimum(gap_low, gap), np.maximum(gap_high, gap)
            flow = lambda x, q: np.concatenate([np.zeros(offset + 1), x[:, members, q].sum(axis=1)])
            rows = slice(None) if region == "US" else slice(a, a + 1)
            out[region, product] = View(
                region, product, level[:, a, p], gap, _over_horizon(run, main[:, 1]), flow(run.main.unmet, 0), flow(run.main.unmet, 1),
                demand[:, rows].sum(axis=1), then[:, rows].sum(axis=1), {k: v[: days + 1, a, p] for k, v in whole.normal.items()}, low, high, gap_low, gap_high, alone)
    return out


def largest(all_views: dict[tuple[str, str], View]) -> tuple[str, str]:
    """The region and fuel with the largest shortfall, with the responses, as every headline and table shows it. Crude counts only if no fuel falls short."""
    size = lambda c: (float(-all_views[c].gap.min()), float(np.abs(all_views[c].gap).max()))
    fuels = [(r, p) for r in PADDS for p in FUELS]
    best = max(fuels, key=size)
    if size(best)[0] > RECOVERED:
        return best
    crude = max(((r, "CRUDE") for r in PADDS), key=size)
    return crude if size(crude)[0] > RECOVERED else max(fuels, key=lambda c: size(c)[1])


# ---------------------------------------------------------------------------
# Numbers for one region and product
# ---------------------------------------------------------------------------
def day_text(d: pd.Timestamp) -> str:
    return f"{d:%Y-%m-%d}"


def recovery_day(v: View) -> int | None:
    """First day after the largest gap on which stocks are back near baseline and stay there."""
    away = np.flatnonzero(np.abs(v.gap[v.turn :]) > max(RECOVERED, 0.05 * abs(v.gap[v.turn])))
    after = v.turn + (int(away[-1]) + 1 if len(away) else 0)
    return after if after < len(v.gap) else None


def cell_numbers(run: Run, v: View) -> dict:
    """Everything the matrix, the map and the comparison table need for one region and product."""
    dates, turn, now = run.whole.dates, v.turn, v.level + v.gap
    end = run.offset + (run.shocked[1] if run.shocked else 0)
    cover = lambda stock, demand, day: float(stock[day] * 1000 / demand[max(day - 1, 0)]) if demand[max(day - 1, 0)] > 0 else None
    below = lambda path: int(np.sum(path[1:] < v.normal["min"][1:])) if np.isfinite(v.normal["min"]).all() else None
    back = recovery_day(v) if v.changed else None
    missing, floor = v.unmet.sum() / 1000, np.flatnonzero(v.unmet > 1e-6)
    lost = float(max(0.0, -(v.quiet - np.cumsum(v.unmet_quiet) / 1000).min()))            # in this order, so that nothing lost is 0 and not -0
    left = float(max(0.0, -v.quiet.min()))
    return {
        "region": v.region, "product": v.product, "changed": v.changed, "model": run.whole.models[v.region, v.product].name if (v.region, v.product) in run.whole.models else None,
        "gap": float(v.gap[turn]), "gap_pct": float(100 * v.gap[turn] / v.level[turn]), "gap_date": day_text(dates[turn]), "gap_low": float(v.gap_low[turn]), "gap_high": float(v.gap_high[turn]),
        "gap_level": float(now[turn]), "gap_baseline": float(v.level[turn]),
        "gap_no_response": float(v.quiet.min() if v.short else v.quiet.max()), "gap_no_response_date": day_text(dates[int(v.quiet.argmin() if v.short else v.quiet.argmax())]),
        "end_date": day_text(dates[end]), "end_change": float(v.gap[end]), "end_change_pct": float(100 * v.gap[end] / v.level[end]), "end_level": float(now[end]),
        "last_change": float(v.gap[-1]),
        "lowest": float(now.min()), "lowest_date": day_text(dates[int(now.argmin())]), "lowest_baseline": float(v.level.min()), "lowest_baseline_date": day_text(dates[int(v.level.argmin())]),
        "days_below_range": below(now), "days_below_range_baseline": below(v.level),
        "cover": cover(now, v.demand_then, turn), "cover_baseline": cover(v.level, v.demand, turn),
        "recovered": back is not None, "recovery_date": day_text(dates[back]) if back is not None else None,
        "lost": lost, "unmet": float(missing), "unmet_from": day_text(dates[int(floor[0])]) if len(floor) else None, "unmet_no_response": float(v.unmet_quiet.sum() / 1000),
        "replacement": left, "replacement_rate": left * 1000 / REPLACE_DAYS,
    }


# ---------------------------------------------------------------------------
# Balance tables
# ---------------------------------------------------------------------------
def periods(run: Run) -> list[dict]:
    """The spans a balance table can cover: the shock, the time since it began, and each month."""
    dates, days, out = run.whole.dates, run.scenario.horizon_days, []

    def add(id: str, label: str, first: int, last: int) -> None:
        out.append({"id": id, "label": label, "first": first, "last": last, "start": day_text(dates[first]), "end": day_text(dates[last]), "days": last - first + 1})

    if run.shocked:
        add("shock", "While the shock lasts", run.offset + run.shocked[0], run.offset + run.shocked[1])
        add("after", "From the shock to the end", run.offset + 1, days)
    else:
        add("after", "Whole horizon", 1, days)
    month = dates[1 : days + 1].to_period("M")
    for m in month.unique():
        inside = np.flatnonzero(month == m) + 1
        whole = len(inside) == m.days_in_month
        add(str(m), f"{m.start_time:%B %Y}" + ("" if whole else f" ({inside[0] and dates[inside[0]].day} to {dates[inside[-1]].day})"), int(inside[0]), int(inside[-1]))
    return out


EXTRA_ROWS = {
    "balancing": ("Balancing term", "What the projected flows need so that they reproduce the baseline stock path. It is the same in every scenario."),
    "unmet_demand": ("Unmet demand", "Demand that stocks could not cover without falling below the lowest level on record. It is taken off product supplied."),
}


def balance_tables(run: Run, spans: list[dict]) -> list[dict]:
    """Average daily rates for every line, region, product and period. Row ids are those of ``analytics/balances.py``."""
    whole, days = run.whole, run.scenario.horizon_days
    lines = [*LINES, "balancing", "unmet_demand"]
    base = np.stack([*[whole.flow(x, days) for x in LINES], whole.balancing(days), np.zeros((days, len(PADDS), len(CORE_PRODUCTS)))])
    changes, change = line_changes(run.main, run.days), np.zeros_like(base)
    for i, x in enumerate(lines):
        if x in changes:
            change[i, run.offset :] = changes[x][..., 0]
    weights = np.stack([(np.arange(1, days + 1) >= s["first"]) & (np.arange(1, days + 1) <= s["last"]) for s in spans]).astype(float)
    weights /= weights.sum(axis=1, keepdims=True)
    rate = lambda a: _with_us(np.einsum("td,ldrp->ltrp", weights, a))
    before, moved = rate(base), rate(change)
    stocks = _with_us(whole.stocks[: days + 1])
    gap = np.zeros((days + 1, len(PADDS), len(CORE_PRODUCTS)))
    for (r, p), i in run.main.ledger.cells.items():
        gap[run.offset :, r, p] = run.main.gap[:, i, 0]
    gap = _with_us(gap)
    first, last = np.array([s["first"] - 1 for s in spans]), np.array([s["last"] for s in spans])
    length = np.array([s["days"] for s in spans])
    country = lambda a: np.where(np.isnan(a).all(axis=1, keepdims=True), np.nan, np.nansum(a, axis=1, keepdims=True))             # a region that reports nothing does not blank the sum
    recent = {x: np.concatenate([whole.recent[x], country(whole.recent[x])], axis=1) for x in LINES}                            # the reported months that each flow starts from
    known = lambda x, a, p: [None if np.isnan(v) else round(float(v), 4) + 0.0 for v in recent[x][:, a, p]] if x in recent else []

    out = []
    for a, region in enumerate(AREAS):
        for p, product in enumerate(CORE_PRODUCTS):
            defined = {r.id: r for r in B.MONTHLY[product]}
            rows: list[dict] = []

            def add(id: str, label: str, side: str, sign: int, unit: str, was: np.ndarray, delta: np.ndarray, note: str = "") -> None:
                tidy = lambda x: (np.round(x, 4) + 0.0).tolist()         # a tenth of a barrel a day. Adding zero turns -0.0 into 0.0
                rows.append({"id": id, "label": label, "side": side, "sign": sign, "unit": unit, "note": note, "baseline": tidy(was), "scenario": tidy(was + delta), "change": tidy(delta), "recent": known(id, a, p)})

            pair = lambda x: (before[lines.index(x), :, a, p], moved[lines.index(x), :, a, p])
            supply = [x for x in defined if x in LINES and LINES[x] > 0]
            uses = [x for x in defined if x in LINES and LINES[x] < 0]
            add("stocks_begin", "Beginning stocks", "position", 0, "MMbbl", stocks[first, a, p], gap[first, a, p])
            for x in supply:
                add(x, defined[x].label, "supply", 1, "kb/d", *pair(x))
            add("balancing", EXTRA_ROWS["balancing"][0], "supply", 1, "kb/d", *pair("balancing"), EXTRA_ROWS["balancing"][1])
            total_in = [sum(pair(x)[k] for x in (*supply, "balancing")) for k in (0, 1)]
            add("total_supply", "Total supply", "supply", 0, "kb/d", *total_in)
            for x in uses:
                add(x, defined[x].label, "disposition", -1, "kb/d", *pair(x))
            add("unmet_demand", EXTRA_ROWS["unmet_demand"][0], "disposition", 1, "kb/d", *pair("unmet_demand"), EXTRA_ROWS["unmet_demand"][1])
            total_out = [sum(pair(x)[k] for x in uses) - pair("unmet_demand")[k] for k in (0, 1)]
            add("total_disposition", "Total disposition", "disposition", 0, "kb/d", *total_out)
            add("stock_change", "Net stock change", "position", 0, "kb/d", (stocks[last, a, p] - stocks[first, a, p]) * 1000 / length, (gap[last, a, p] - gap[first, a, p]) * 1000 / length)
            add("stocks_end", "Ending stocks", "position", 0, "MMbbl", stocks[last, a, p], gap[last, a, p])
            use = pair("refinery_inputs" if product == "CRUDE" else "product_supplied")
            cover = lambda s, d: np.divide(s * 1000, d, out=np.full(len(d), np.nan), where=d > 0)
            was, then = cover(stocks[last, a, p], use[0]), cover(stocks[last, a, p] + gap[last, a, p], use[0] + use[1])
            add("days_supply", "Days of supply", "position", 0, "days", was, then - was, "Ending stocks divided by average " + ("refinery inputs." if product == "CRUDE" else "product supplied."))
            out.append({"region": region, "product": product, "rows": rows})
    return out


# ---------------------------------------------------------------------------
# Corridors, production and responses
# ---------------------------------------------------------------------------
def corridor_changes(run: Run) -> list[dict]:
    """Movements between regions that the shocks or the responses change, largest first."""
    out, base = [], run.base.corridor(run.days)
    last = run.shocked[1] if run.shocked else run.days
    for (o, d, p), change in run.main.ledger.corridors.items():
        main, quiet = change[:, 0], change[:, 1]
        if max(np.abs(main).max(), np.abs(quiet).max()) < 0.05:
            continue
        before = float(base[:last, o, d, p].mean())
        during = float(main[:last].mean())
        out.append({
            "origin": PADDS[o], "destination": PADDS[d], "product": CORE_PRODUCTS[p], "baseline": before, "scenario": before + during, "change": during,
            "change_pct": 100 * during / before if before > 0 else None, "volume": float(main.sum() / 1000), "by_shock": float(quiet.sum() / 1000), "by_response": float((main - quiet).sum() / 1000),
        })
    return sorted(out, key=lambda x: -abs(x["volume"]))


def shock_moves(run: Run) -> list[Move]:
    """What each shock changes in the central case, after the limits of each flow."""
    return moves_of(run.ctx, run.makers, Cases(run.ctx.book))[0]


def production_effects(run: Run, moves: list[Move]) -> list[dict]:
    """What refineries lose: the crude that is not run, and every product that is not made. One entry for each cause."""
    out = []
    names = {s.id: describe(s) for s in run.shocks}
    for m in moves:
        kind, region = m.flow[0], m.flow[1]
        if kind == "runs" and m.slate:
            out.append(_slate(run, m.shock, names[m.shock], region, m.facts["area"], m.facts.get("plant"), -m.change[0], {p: -m.change[0] * share[0] for p, share in m.slate.items()}))
        elif kind == "output" and "unit" in m.facts and m.flow[2] == FUELS[0]:          # one entry for each unit outage
            out.append(_unit(run, [x for x in moves if x.shock == m.shock and "unit" in x.facts], names[m.shock]))
    for r, region in enumerate(PADDS):
        cut = run.main.runs_cut[:, r, 0]
        if cut.sum() > 10.0:
            out.append(_slate(run, None, f"{area_name(region)} runs cut because crude ran short", region, region, None, cut, {p: run.main.output_cut[r, P[p]][:, 0] for p in FUELS}))
    return out


def _unit(run: Run, moves: list[Move], label: str) -> dict:
    """What one unit outage changes, day by day, after every limit that the run applied."""
    facts, change = moves[0].facts, {m.flow[2]: m.change[0] for m in moves if m.flow[0] == "output"}
    crude = next((m.change[0] for m in moves if m.flow[0] == "runs"), np.zeros(run.days))
    kept = np.divide(crude, facts["crude"], out=np.ones(run.days), where=np.abs(facts["crude"]) > 1e-9)             # below 1 where the region runs too little crude for the whole loss
    change |= {p: x * kept for p, x in facts["others"].items()}
    total, peak = (lambda x: 0.0 - float(x.sum() / 1000)), (lambda x: 0.0 - float(x[np.abs(x).argmax()]))          # in this order, so that no change is 0 and not -0
    rows = [{"product": E.YIELD_OF.get(p, p), "name": E.product_name(E.YIELD_OF.get(p, p)), "yield_pct": None, "volume": total(x), "rate": peak(x), "modelled": p in FUELS} for p, x in change.items()]
    how = f"the {facts['name']} out of service" if not facts["available"] else f"{show(facts['available'])}% of the {facts['name']} at work"
    return {"shock": moves[0].shock, "label": label, "region": moves[0].flow[1], "plant": facts["plant"], "crude": total(crude), "crude_rate": peak(crude), "period": None, "total_pct": None,
            "rows": sorted((x for x in rows if x["modelled"] or abs(x["volume"]) > SMALL), key=lambda x: -x["volume"]),
            "note": f"From BARREL's refinery process model with {how}. A negative loss means that the plant makes more of that product."}


def _slate(run: Run, shock: str | None, label: str, region: str, area: str, plant: str | None, lost: np.ndarray, fuels: dict[str, np.ndarray]) -> dict:
    """Lost crude runs, as every product that would have come from them. ``lost`` is kb/d by day, and ``fuels`` holds the same for each fuel that the scenario follows."""
    crude, peak = float(lost.sum() / 1000), float(lost.max())
    found = E.yields(run.ctx.repo, area, *run.ctx.period)
    used = {E.YIELD_OF[p]: made for p, made in fuels.items()}
    slate = {**found.slate, **{E.YIELD_OF[p]: run.ctx.book.items[f"yield.{area}.{p}"].central for p in fuels}}
    order = sorted(slate, key=lambda p: (p == "PROCESSING_GAIN", -slate[p]))
    rows = [{"product": p, "name": E.product_name(p), "yield_pct": slate[p], "volume": float(used[p].sum() / 1000) if p in used else crude * slate[p] / 100,
             "rate": float(used[p].max()) if p in used else peak * slate[p] / 100, "modelled": p in used} for p in order]
    total = sum(slate.values())
    note = (f"EIA's average yields for {region_name(area)}, {found.period}. EIA counts more barrels out than in, because products take more space than crude. "
            f"The processing gain takes that back, so the lines add up to {total:.1f}% of the crude.")
    return {"shock": shock, "label": label, "region": region, "plant": plant, "crude": crude, "crude_rate": peak, "period": found.period, "total_pct": total, "rows": rows, "note": note}


def downstream(run: Run, production: list[dict]) -> list[dict]:
    """Who else depends on a region that loses production, and what each buyer loses if the region shares the loss out."""
    fuel_of, lost, book = {v: k for k, v in E.YIELD_OF.items()}, {}, run.ctx.book.items
    passed = book[PASSED].central / 100 if PASSED in book else None
    harder = book[EXPORTS_FIRST].central if passed is not None else 1.0
    for x in production:
        for row in x["rows"] if passed is None or x["shock"] else []:           # buyers share what a shock takes, but not runs that stop later for want of crude
            if row["product"] in fuel_of and row["volume"] > 0.005:
                key = (x["region"], fuel_of[row["product"]])
                rate, amount = lost.get(key, (0.0, 0.0))
                lost[key] = rate + row["rate"], amount + row["volume"]
    days, out = run.shocked[1] if run.shocked else run.days, []
    average = lambda line: run.base.flow(line, days).mean(axis=0)
    demand, exports, corridors = average("product_supplied"), average("exports"), run.base.corridor(days).mean(axis=0)
    for (region, product), (rate, amount) in lost.items():
        o, p = R[region], P[product]
        buyers = [("own", region, demand[o, p]), ("exports", None, exports[o, p]), *(("region", d, corridors[o, R[d], p]) for d in PADDS if d != region)]
        counts = lambda kind, v: max(float(v), 0.0) * (harder if kind == "exports" else 1.0)
        total = sum(counts(kind, v) for kind, _, v in buyers)
        if total <= 0:
            continue
        rows = []
        for kind, where, v in buyers:
            share, use = counts(kind, v) / total, float(demand[R[where], p]) if where else 0.0
            if share < 0.002:
                continue
            if passed is not None:                          # what buyers do not lose stays with the region's own tanks
                share = 1 - passed * (1 - share) if kind == "own" else passed * share
            rows.append({"kind": kind, "region": where, "label": "Exports" if kind == "exports" else f"{area_name(where)} demand" if kind == "own" else f"Shipped to {PLACE[where]}", "baseline": float(v), "share_pct": 100 * share,
                         "rate": rate * share, "volume": amount * share, "demand_pct": 100 * rate * share / use if use > 0 else None})
        rows.sort(key=lambda x: -x["baseline"])
        out.append({"region": region, "product": product, "rate": rate, "volume": amount, "rows": rows,
                    "note": (f"The lost {FUEL[product]}, split over the buyers of {area_name(region)} barrels. Exports fall {show(round(harder, 1))} times as much as shipments to other regions, in percent. These amounts are missing about "
                             f"{show(book[PASSED_AFTER].central)} days after the loss, before any response. {area_name(region)} tanks cover the part of local demand.") if passed is not None else
                            (f"The lost {FUEL[product]}, split in proportion to where {area_name(region)} barrels go in the baseline. This table is arithmetic on its own. In the stock paths, {area_name(region)} tanks take the loss first. "
                             "To pass it on, share the loss with buyers.")})
    return sorted(out, key=lambda x: -x["volume"])


def lever_rows(run: Run) -> list[dict]:
    """Every response, on or off, with its size, timing and use."""
    active, out = {x.id: x for x in run.levers}, []
    scratch = replace(run.ctx, book=Book(run.scenario.overrides), warnings=[])
    for r in run.responses:
        lever = active.get(r.id)
        book = run.ctx.book if lever else scratch.book
        x = lever or compile_response(r, scratch)
        used, helped = (a[x.id][:, 0] if lever else np.zeros(1) for a in (run.main.volumes, run.main.helped))
        worked = np.flatnonzero(used > 1e-6)
        value = lambda i: book.items[i].central
        out.append({
            "id": r.id, "type": r.type, "label": x.label, "region": r.region, "product": r.product, "partner": x.partner, "enabled": r.enabled, "suggested": run.suggested,
            "spec": r.model_dump(mode="json"), "delay_days": value(x.delay), "ramp_days": value(x.ramp), "limit": value(x.limit), "usual_limit": usual_limit(run.ctx, x), "baseline": x.room.now, "best": x.room.best, "room": x.room.size,
            "volume": float(used.sum() / 1000), "peak": float(used.max()), "product_volume": float(helped.sum() / 1000), "product_peak": float(helped.max()),
            "start": day_text(run.base.dates[int(worked[0]) + 1]) if len(worked) else None,
            "end": day_text(run.base.dates[int(worked[-1]) + 1]) if len(worked) else None, "basis": book.items[x.limit].basis,
        })
    return out


def supply_options(ctx: Context, region: str, product: str, rate: float) -> list[dict]:
    """Where ``rate`` kb/d of extra supply could come from, and whether the last five years show room for it. The easiest source comes first."""
    base, days, here = ctx.base, ctx.look, PLACE[region]
    options = [("imports", room(base, "imports", region, product, None, days)), ("exports", room(base, "exports", region, product, None, days)), ("receipts", best_partner(base, region, product, days, {}))]
    if product != "CRUDE":
        options.append(("runs", best_runner(ctx, region, product, {}) or room(base, "runs", region, product, None, days)))
    rows = []
    for kind, space in options:
        if space is None:                                       # no region has more to send
            continue
        need, there = rate, PLACE.get(space.partner, "")
        if kind == "runs":
            need = rate / (ctx.book.items[ctx.yields(space.partner or region)[product]].central / 100)
        label = {"imports": f"More imports into {here}", "exports": f"Fewer exports from {here}", "runs": f"Higher {area_name(space.partner or region)} refinery runs",
                 "receipts": f"Less shipped to {there}" if space.less else f"More from {there}"}[kind]
        rows.append({"type": kind, "label": label, "partner": space.partner, "needed": need, "baseline": space.now, "best": space.best, "room": space.size, "enough": bool(space.size >= need)})
    return sorted(rows, key=lambda x: x["needed"] / max(x["room"], 1e-6))


def what_would_fix_it(v: View, numbers: dict, ctx: Context) -> dict | None:
    """The extra supply that would bring one region back to baseline, and whether history shows room for it."""
    if v.region == "US" or numbers["replacement"] < RECOVERED:
        return None
    rate = numbers["replacement_rate"]
    return {"region": v.region, "product": v.product, "volume": numbers["replacement"], "days": REPLACE_DAYS, "rate": rate, "options": supply_options(ctx, v.region, v.product, rate),
            "note": f"Each line on its own, to make up the gap in {REPLACE_DAYS} days. Room is the distance from the baseline to the most helpful month of the last five years at this time of year. For refinery runs the figures are crude throughput."}


# ---------------------------------------------------------------------------
# Assumptions and what matters most
# ---------------------------------------------------------------------------
def amount(x: float, unit: str) -> str:
    """A value the way the screen prints it. An exact one has no zeros at the end: "14 days". A rounded one keeps them, as in a table: "3.50 MMbbl"."""
    digits = {"kb/d": 0 if abs(x) >= 99.95 else 1, "MMbbl": 1 if abs(x) >= 9.995 else 2, "%": 1, "days": 1}.get(unit)
    text = show_exact(x) if digits is None else f"{x:,.{digits}f}"
    if "." in text and abs(x - float(text.replace(",", ""))) < 1e-9:
        text = text.rstrip("0").rstrip(".")
    return f"{text.replace('-', '−')}{'%' if unit == '%' else f' {unit}'}".strip()


def assumption_rows(book: Book) -> list[dict]:
    limit = lambda x: float(x) if np.isfinite(x) else None
    return [{"id": a.id, "label": a.label, "group": a.group, "unit": a.unit, "low": a.low, "central": a.central, "high": a.high, "data_class": a.data_class.value, "basis": a.basis,
             "refs": list(a.refs), "in_band": a.in_band and a.low < a.high, "changed": a.changed, "least": limit(a.bounds[0]), "most": limit(a.bounds[1]),
             "original": dict(zip(("low", "central", "high"), a.original)) if a.original else None} for a in book.items.values()]


def sensitivity(run: Run, v: View, top: int = 12) -> dict:
    """Each assumption at its low and high value alone, ranked by how far it moves the largest gap."""
    base, rows = float(v.gap[v.turn]), []
    if v.alone is not None:
        ends = v.extreme(v.alone)
        for n, a in enumerate(run.cases.alone):
            low, high = float(ends[2 * n]), float(ends[2 * n + 1])
            if abs(high - low) > max(0.002, 0.004 * abs(base)):
                rows.append({"id": a.id, "label": a.label, "low": {"input": amount(a.low, a.unit), "result": low}, "high": {"input": amount(a.high, a.unit), "result": high}, "swing": abs(high - low)})
    rows.sort(key=lambda x: -x["swing"])
    return {"region": v.region, "product": v.product, "measure": f"Largest gap to baseline, {area_name(v.region)} {FUEL[v.product]} stocks", "unit": "MMbbl", "base": base, "rows": rows[:top], "left_out": max(len(rows) - top, 0)}


# ---------------------------------------------------------------------------
# Sentences
# ---------------------------------------------------------------------------
def volume(x: float) -> str:
    """MMbbl as every table, chart and map of BARREL prints it: two decimals below ten, and one from there up. So a sentence and the figure beside it show the same digits."""
    return f"{abs(x):,.{1 if abs(x) >= 9.995 else 2}f} MMbbl"


def about(x: float) -> str:
    """The usual size of an error, in MMbbl. Two figures say all that is known about it."""
    return f"{abs(x):,.{1 if abs(x) >= 0.995 else 2}f} MMbbl"


def rounded(a: np.ndarray) -> list[float]:
    """Stocks by day for a chart. Four decimals, because the screen shows two: a figure that was rounded to three first could end up one digit away from the same figure in a table."""
    return (np.round(a, 4) + 0.0).tolist()              # adding zero turns -0.0 into 0.0


def listed(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} and {parts[-1]}"


def side_effect(run: Run, v: View, left: float) -> str:
    """Why stocks stay away from baseline: higher refinery runs for another fuel use crude and make every fuel, and late cargoes come on top of what replaced them."""
    after, who = 0.0, []
    for x in run.levers:
        if x.type != "runs" or (x.partner or x.region) != v.region or x.product == v.product:
            continue
        share = -1.0 if v.product == "CRUDE" else run.ctx.book.items[x.yields[v.product]].central / 100
        moved = float(run.main.volumes[x.id][:, 0].sum()) * share / 1000
        if abs(moved) > 0.005:
            after, who = after + moved, [*who, FUEL[x.product]]
    if after * left <= 0 or abs(after) < 0.5 * abs(left):
        late = left > 0 and any(s.enabled and s.type == "import_delay" and (s.region, s.product) == (v.region, v.product) for s in run.shocks)
        extra = sum(float(run.main.helped[x.id][:, 0].sum()) for x in run.levers if (x.region, x.product) == (v.region, v.product)) / 1000
        return ", because the late cargoes arrive on top of the extra supply" if late and extra > 0.5 * left else ""
    return ", because the extra refinery runs use crude" if v.product == "CRUDE" else f", because the extra refinery runs for {listed(list(dict.fromkeys(who)))} also make {FUEL[v.product]}"


def bottom(run: Run, v: View, quiet: bool = False) -> tuple[str, str]:
    """Where stocks stop: in words for a sentence with the figure, and without it. That is the lowest level on record, or the lowest point of the baseline if it lies lower still."""
    floor = run.ctx.book.items.get(f"floor.{v.region}.{v.product}")
    if floor is None:                                           # the country as a whole has no floor of its own
        return "the lowest level on record", "the lowest level on record"
    dry = np.flatnonzero((v.unmet_quiet if quiet else v.unmet) > 1e-6)
    own = float(v.level[run.offset + 1 : (int(dry[0]) if len(dry) else len(v.level)) + 1].min())               # up to the day on which stocks first reach it
    if own < floor.central - RECOVERED:
        return f"{volume(own)}. That is the lowest point of the baseline, which already lies below the lowest level on record ({number_of(floor.central)})", "the lowest point of the baseline"
    return f"{volume(floor.central)}, the lowest level on record", "the lowest level on record"


def sentences(run: Run, v: View, n: dict, cause: str, levers: list[dict]) -> tuple[str, list[str]]:
    """A headline and up to five sentences about one region and product. Each one states a result of this scenario."""
    year = run.scenario.horizon_days > 200
    when = lambda text: plain_date(pd.Timestamp(text), year=year)
    name, what = f"{area_name(v.region)} {FUEL[v.product]}", f"{area_name(v.region)} {FUEL[v.product]} stocks"
    if not run.shocked:
        return "This scenario has no shock yet. The chart shows the baseline.", []
    if not v.changed:
        return f"Nothing in this scenario changes {what}.", []
    if max(np.abs(v.gap).max(), np.abs(v.quiet).max()) < TINY:
        return f"This scenario changes {what} by less than 0.01 MMbbl.", [cause] if cause else []
    side = "below" if v.gap[v.turn] < 0 else "above"
    head = f"In this scenario, {what} reach {volume(n['gap_level'])} on {when(n['gap_date'])}, {volume(n['gap'])} {side} baseline."
    if abs(v.gap[v.turn]) < TINY:
        head = f"In this scenario, the responses keep {what} at baseline."
    out = [cause] if cause else []

    working = sorted((x for x in levers if x["enabled"] and x["product_volume"] > 0.005 and (x["region"], x["product"]) == (v.region, v.product)), key=lambda x: -x["product_volume"])
    if v.region != "US" and v.quiet.min() < -RECOVERED:
        if working:
            top = working[0]
            label = top["label"][0].lower() + top["label"][1:]
            same = volume(n["gap_no_response"]) == volume(n["gap"])                                # as printed, so that the words never contradict the figures
            if same and n["unmet_no_response"] > 0.005:
                first = f"With no response, {volume(n['unmet_no_response'])} of demand would go unmet."
            elif same:
                first = "With no response, the gap would be just as large, because responses take time to start."
            else:
                first = f"With no response, the gap would reach {volume(n['gap_no_response'])}."
            out.append(f"{first} The response that adds most is {label}, at up to {show(round(top['product_peak']))} kb/d.")
        elif not any(x["enabled"] for x in levers):
            out.append("BARREL suggests no response here, so this run has none." if run.suggested else "This run assumes that the market does not respond.")
    if n["unmet"] > 0.005:
        out.append(f"From {when(n['unmet_from'])}, stocks alone cannot cover the loss without falling below {bottom(run, v)[0]}. BARREL counts {volume(n['unmet'])} as unmet demand.")
    elif n["unmet_no_response"] > 0.005 and working and not any("would go unmet" in x for x in out):
        out.append(f"With no response, {volume(n['unmet_no_response'])} of demand would go unmet, because stocks would reach {bottom(run, v, quiet=True)[1]}.")
    if n["recovered"] and n["unmet"] <= 0.005:
        out.append(f"Stocks are back at baseline on {when(n['recovery_date'])}.")
    elif not n["recovered"]:
        out.append(f"Stocks are still {volume(n['last_change'])} {'below' if n['last_change'] < 0 else 'above'} baseline when the scenario ends on {when(day_text(run.whole.dates[run.scenario.horizon_days]))}{side_effect(run, v, n['last_change'])}.")
    if run.many is not None and side == "below":
        near, far = -n["gap_high"], -n["gap_low"]                               # how far below baseline, at both ends of the band
        miss = usual_miss(run, v)
        text = "" if far - near <= 0.02 or volume(near) == volume(far) else f"The 80% band for the gap on that day runs from {volume(near)} to {volume(far)}." if near > -0.005 else f"The 80% band on that day runs from {volume(far)} below baseline to {volume(near)} above it."
        if miss and miss > abs(n["gap"]):
            text += f"{' ' if text else ''}The baseline itself can be wrong by {about(miss)} that far ahead, so a gap of this size may not stand out in the weekly data."
        if text:
            out.append(text)
    return head, out


def short_help(x: dict) -> str:
    """A response in few words, for a line about the market whose shortage it answers: "more imports", "less to the Midwest"."""
    there = x["partner"] if x["partner"] != x["region"] else None
    return {"imports": "more imports", "exports": "fewer exports", "demand": "lower demand", "runs": f"higher {f'{area_name(there)} ' if there else ''}refinery runs",
            "receipts": f"{'less to' if x['label'].startswith('Less') else 'more from'} {PLACE[there] if there else 'another region'}"}[x["type"]]


def facts(run: Run, v: View, n: dict, causes: list[dict], levers: list[dict]) -> list[dict]:
    """The same result as labels and figures, for a reader who scans. ``text`` is empty while the band is still to be worked out."""
    if not run.shocked or not v.changed:
        return []
    out, year = list(causes), run.scenario.horizon_days > 200
    add = lambda id, label, text: out.append({"id": id, "label": label, "text": text})
    when = lambda text: plain_date(pd.Timestamp(text), year=year)
    if max(np.abs(v.gap).max(), np.abs(v.quiet).max()) < TINY:
        return out
    side = lambda x: "below" if x < 0 else "above"
    if v.region != "US" and v.quiet.min() < -RECOVERED:
        working = sorted((x for x in levers if x["enabled"] and x["product_volume"] > TINY and (x["region"], x["product"]) == (v.region, v.product)), key=lambda x: -x["product_volume"])
        if working:
            add("quiet", "With no response", f"{volume(n['unmet_no_response'])} of demand unmet" if n["unmet_no_response"] > TINY else f"{volume(n['gap_no_response'])} below baseline, on {when(n['gap_no_response_date'])}")
            top = working[0]
            add("help", "Largest help", f"{short_help(top)}, up to {show(round(top['product_peak']))} kb/d")
        else:
            add("help", "Responses", "none" if not any(x["enabled"] for x in levers) else "none for this market")
    if n["unmet"] > TINY:
        add("unmet", "Unmet demand", f"{volume(n['unmet'])} from {when(n['unmet_from'])}, at {bottom(run, v)[1]}")
    if n["cover"] is not None and n["cover_baseline"] is not None:
        less = n["cover"] - n["cover_baseline"]
        add("cover", "Days of supply", f"{n['cover']:.1f} on {when(n['gap_date'])}, " + ("as in the baseline" if abs(less) < 0.05 else f"{abs(less):.1f} {'fewer' if less < 0 else 'more'} than in the baseline"))
    if n["recovered"] and n["unmet"] <= TINY:
        add("back", "Back at baseline", when(n["recovery_date"]))
    elif not n["recovered"]:
        add("back", "Back at baseline", f"not by {when(day_text(run.whole.dates[run.scenario.horizon_days]))}: still {volume(n['last_change'])} {side(n['last_change'])}{side_effect(run, v, n['last_change'])}")
    if v.gap[v.turn] < -TINY and run.scenario.draws:
        near, far = -n["gap_high"], -n["gap_low"]
        add("band", "80% band", None if run.many is None else f"within {0.1 if abs(near) >= 9.995 else 0.01} MMbbl of that gap" if volume(near) == volume(far) else f"{number_of(near)} to {volume(far)} below baseline" if near > -TINY
            else f"{volume(far)} below baseline to {volume(near)} above it")
    miss = usual_miss(run, v)
    if miss:
        add("miss", "Baseline's own error", f"{about(miss)} that far ahead" + (", so weekly data may not show the gap" if miss > abs(n["gap"]) else ""))
    return out


def number_of(x: float) -> str:
    """The figure of ``volume`` without its unit, for a list that names the unit once."""
    return volume(x).split(" ")[0]


def usual_miss(run: Run, v: View) -> float | None:
    """Half-width of the 80% band around the baseline on the day of the largest gap: how wrong the baseline usually is."""
    days = run.scenario.horizon_days
    band = baseline_band(run.ctx.repo, run.whole, days)[:, v.turn, AREAS.index(v.region), P[v.product]]
    return float((band[1] - band[0]) / 2) if np.isfinite(band).all() else None


WHAT_MOVES = {"import_cut": ("imports", "rise", "fall"), "export_change": ("exports", "rise", "fall"), "demand_change": ("demand", "rises", "falls"), "supply_change": ("supply", "rises", "falls")}


def _cause(run: Run, all_views: dict[tuple[str, str], View], moves: list[Move], production: list[dict]) -> tuple[str, list[dict]]:
    """What the shocks take away, before any response: in sentences, and as labels with figures. Two at most, the most direct ones first."""
    change = lambda s, kind="": sum(float(m.change[0].sum()) for m in moves if m.shock == s.id and m.flow[0].startswith(kind) and not m.facts.get("passed")) / 1000
    parts, active = [], [s for s in run.shocks if s.enabled]                 # each part is a sentence, a label and a text
    split = lambda amounts: listed([f"{volume(x) if i == 0 else number_of(x)} {'of ' if i == 0 else ''}{FUEL[p]}" for i, (p, x) in enumerate(amounts)])
    out_of = lambda x: listed([f"{volume(r['volume'])} less {FUEL[p]}" for p in FUELS for r in x["rows"] if r["product"] == E.YIELD_OF[p] and r["volume"] > 0.005] or ["less of every fuel"])
    direct, units, forced = [x for x in production if x["shock"] and x["period"]], [x for x in production if not x["period"]], [x for x in production if not x["shock"] and x["crude"] > 0.25]
    if direct:
        both = {"rows": [{"product": E.YIELD_OF[p], "volume": sum(r["volume"] for x in direct for r in x["rows"] if r["product"] == E.YIELD_OF[p])} for p in FUELS]}
        places = list(dict.fromkeys(area_name(x["region"]) for x in direct))
        made = [(p, r["volume"]) for p, r in zip(FUELS, both["rows"]) if r["volume"] > TINY]
        crude = sum(x["crude"] for x in direct)
        parts.append((f"{listed(places)} refineries run {volume(crude)} less crude. At reported yields that means {out_of(both)}.",
                      "Not refined", f"{volume(crude)} of crude" + (f": {', '.join(f'{number_of(x)} {FUEL[p]}' for p, x in made)}" if made else "")))
    if units:
        amounts = {p: sum(r["volume"] for x in units for r in x["rows"] if r["product"] == E.YIELD_OF[p]) for p in FUELS}
        lost = [(p, x) for p, x in amounts.items() if x > TINY]
        if lost:
            what = f"the loss from the unit outage{'s' if len(units) > 1 else ''}" if direct else "the loss"
            parts.append((f"The process model puts {what} at {listed([f'{volume(x)} of {FUEL[p]}' for p, x in lost])}.", "Not made", split(lost)))
    shared = {kind: -sum(float(m.change[0].sum()) for m in moves if m.facts.get("passed") and m.flow[0] == kind) / 1000 for kind in ("corridor", "exports")}
    if max(shared.values()) > 0.005:
        gone, late = [(shared[kind], where) for kind, where in (("corridor", "to other regions"), ("exports", "abroad")) if shared[kind] > TINY], run.ctx.book.items[PASSED_AFTER].central
        parts.append((f"Buyers share the loss{f', about {show(late)} days later' if late > 1 else ''}: {listed([f'{volume(x)} less goes {where}' for x, where in gone])}.",
                      "Buyers get less", ", ".join(f"{volume(x) if i == 0 else number_of(x)} {where}" for i, (x, where) in enumerate(gone))))
    if any(s.type == "corridor_cut" for s in active):
        moved = [x for x in corridor_changes(run) if x["by_shock"] < -0.005]
        origins = sorted({x["origin"] for x in moved})
        if origins:
            at = max(origins, key=lambda o: sum(-x["by_shock"] for x in moved if x["origin"] == o))
            product, single = moved[0]["product"], len({x["product"] for x in moved}) == 1
            gain = sum(all_views[at, p].quiet for p in {x["product"] for x in moved if x["origin"] == at}).max()             # every fuel that stays there
            kept, whose = volume(sum(-x["by_shock"] for x in moved)), f"{area_name(at)} {f'{FUEL[product]} stocks' if single else 'stocks'}"
            parts.append((f"The cut keeps {kept} where it came from, so {whose} rise by up to {volume(gain)}.", "Stays at the origin", f"{kept}, so {whose} rise by up to {number_of(gain)}"))
    for s in active:
        if s.type == "import_delay":
            late, days_late = sum(float(-m.change[0].sum()) for m in moves if m.shock == s.id) / 1000, f"{show(s.delay_days)} day{'' if s.delay_days == 1 else 's'}"
            parts.append((f"The late cargoes arrive {days_late} after they were due, so the total does not change.", "Arrives late", f"{volume(late)}, {days_late} after it was due"))
        elif s.type == "cold_snap":
            slope = run.ctx.book.items[f"cold.{s.region}.{s.product}"].central
            total = change(s)
            parts.append((f"Each extra degree of cold {'adds' if slope >= 0 else 'takes away'} about {show(abs(round(slope, 1)))} kb/d of demand, measured on past winters.",
                          "Extra demand" if total >= 0 else "Lower demand", f"{volume(total)}, about {show(abs(round(slope, 1)))} kb/d for each degree"))
        elif s.type in WHAT_MOVES:
            total = change(s)
            blend = f" Ethanol covers about {run.ctx.book.items[f'ethanol.{s.region}'].central:.0f}% of that, and gasoline stocks cover the rest." if s.type == "demand_change" and s.product == "GASOLINE" else ""
            what, up, down = WHAT_MOVES[s.type]
            parts.append((f"{area_name(s.region)} {FUEL[s.product]} {what} {up if total > 0 else down} by {volume(total)} in total.{blend}",
                          f"{'Extra' if total > 0 else 'Lower' if what == 'demand' else 'Fewer' if what in {'imports', 'exports'} else 'Less'} {what}",
                          f"{volume(total)} in all" + (f", of which ethanol covers about {run.ctx.book.items[f'ethanol.{s.region}'].central:.0f}%" if blend else "")))
        elif s.type == "spec_transition":
            made, bought = change(s, "output"), change(s, "imports")
            parts.append((f"{area_name(s.region)} gasoline output falls by {volume(made)} and imports fall by {volume(bought)}.", "Lost gasoline", f"{volume(made)} of output and {number_of(bought)} of imports"))
    if forced:
        x = max(forced, key=lambda x: x["crude"])
        first = int(np.flatnonzero(run.main.runs_cut[:, R[x["region"]], 0] > 1e-6)[0])
        when = plain_date(run.base.dates[first + 1], year=run.scenario.horizon_days > 200)
        parts.append((f"{area_name(x['region'])} crude stocks reach their lowest level on record on {when}, so refineries there run {volume(x['crude'])} less crude. At reported yields that means {out_of(x)}.",
                      "Runs out of crude", f"{area_name(x['region'])} on {when}, so refineries run {volume(x['crude'])} less"))
    parts = list(dict.fromkeys(parts[:2]))
    return " ".join(p[0] for p in parts), [{"id": f"cause{i + 1}", "label": label, "text": text} for i, (_, label, text) in enumerate(parts)]


# ---------------------------------------------------------------------------
# The whole response
# ---------------------------------------------------------------------------
#: The rule of the project, in the limits of every answer about a hypothetical outage. A test asks for it.
NO_INSTRUCTIONS = ("Every event here is hypothetical, and every result is arithmetic for whole regions. It says nothing about how a site works or fails. "
                   "BARREL gives no instructions for operating or disrupting real sites.")

LIMITS = (
    "The lowest level on record stands in for the least that tanks need, which is not public. Demand that would take stocks below it counts as unmet.",
    "When a region runs dry, its shipments fall only as far as the responses allow. The rest shows as unmet demand there, although buyers elsewhere would share it in practice.",
    "Surplus barrels stay in tanks. BARREL does not limit storage, and it does not cut production or imports when stocks are high.",
    "Responses fade as the gap closes and never lift stocks above baseline. Real cargoes already at sea would still arrive.",
    "Regions are single points. A shortage inside part of a region does not show.",
    NO_INSTRUCTIONS,
)


#: From ``track_record``: the largest gap in five past losses, on average, in the engine and in reality. MMbbl below what is usual. A test works them out again.
TRACK_RECORD = {("P3", "GASOLINE"): (8.9, 8.1), ("P1", "GASOLINE"): (6.2, 3.5), ("US", "GASOLINE"): (13.5, 12.1), ("P3", "DISTILLATE"): (6.4, 7.2), ("US", "DISTILLATE"): (7.3, 14.5)}
RECORD_FROM = pd.Timestamp("2023-05-01", tz="UTC")          # a view from before then must not know how the last of these losses ended


def limits(run: Run) -> list[str]:
    """What the model leaves out and how far it can be trusted, the most important things first."""
    out = ["BARREL does not model prices. In a real shortage, prices would change demand, imports and refinery runs."]
    seen = E.squeeze(run.ctx.repo)
    if seen:
        out.append(f"The responses assume that barrels can be had elsewhere. That fails when other markets are short as well. East Coast distillate stocks fell from {seen.stocks[0]:.1f} MMbbl at the end of 2021 to {seen.stocks[1]:.1f} in {seen.low_date:%B %Y}. Between February and April 2022, imports fell from {seen.imports[0]:,.0f} to {seen.imports[1]:,.0f} kb/d, "
                   f"receipts from the Gulf Coast fell from {seen.receipts[0]:,.0f} to {seen.receipts[1]:,.0f} kb/d, and Gulf Coast exports rose from {seen.exports[0]:,.0f} to {seen.exports[1]:,.0f} kb/d. "
                   "To test such a market, switch the responses off.")
    asked = run.ctx.repo.as_of
    if any(s.enabled and cuts_refining(s) for s in run.shocks):
        if asked is None or pd.Timestamp(asked) >= RECORD_FROM:
            pair = lambda region, product: "{:.1f} against {:.1f}".format(*TRACK_RECORD[region, product])
            out.append("BARREL was tested on five past losses of Gulf Coast refining, from Harvey in 2017 to the cold of December 2022. It saw only what was known on the day before, and how far refinery runs then fell. The largest gap in stocks, engine against reality and "
                       f"averaged over the five, was {pair('P3', 'GASOLINE')} MMbbl for Gulf Coast gasoline, {pair('US', 'GASOLINE')} for US gasoline, {pair('P1', 'GASOLINE')} for East Coast gasoline and {pair('P3', 'DISTILLATE')} for Gulf Coast distillate. "
                       f"For US distillate it was only {pair('US', 'DISTILLATE')}. In single events the result was between a quarter of what happened and almost three times as much.")
        found = E.shared_losses(run.ctx.repo)
        if found:
            out.append(f"Crude that refineries do not run stays in tanks here. In {len(found.crude)} past losses, Gulf Coast crude stocks rose by only {np.mean(list(found.crude.values())):.0f}% of it on average, because production, imports and exports changed as well. So the crude build in this scenario is probably too high.")
    return [*out, *LIMITS]


def baseline_note(run: Run, v: View) -> dict:
    whole, model = run.whole, run.whole.models.get((v.region, v.product))
    latest = f"{whole.flows_through:%B %Y}"
    first = f"{whole.flows_through - pd.offsets.MonthEnd(2):%B}"
    if model:
        rule = f"The first {max(model.weeks)} weeks follow BARREL's weekly model ({model.name}). After that the path adds the average change over the same weeks of the last five years."
    elif v.region == "US" and whole.models:
        rule = "The United States is the sum of the five regions. Each follows BARREL's weekly model for the first 12 weeks, then the usual change for the season. The sum can differ from the forecast for the whole country."
    else:
        rule = "The path adds the average change over the same weeks of the last five years to the latest stocks. No trained model covers this date."
    miss = usual_miss(run, v)
    return {
        "origin": day_text(whole.origin), "flows_through": day_text(whole.flows_through), "model": model.name if model else None, "model_version": model.version if model else None,
        "method": f"{rule} Flows start from the average of {first} to {latest} and move with the season. A balancing term makes them match the stock path.",
        "usual_miss": miss, "usual_miss_note": f"On {plain_date(whole.dates[v.turn])}, eight in ten past baselines were within about {about(miss)} of what happened." if miss else None,
    }


def band_note(run: Run) -> dict:
    return {
        "level": 80, "draws": run.cases.draws,
        "covers": "Yields, utilization, how a shared loss reaches the buyers, the size, timing and pace of responses, recovery time, the measured effect of cold, the lowest possible stocks, and the baseline's own past errors.",
        "leaves_out": "The size and length of the shocks, which you set. Other events, price effects, limits on storage, and later revisions by EIA.",
        "note": "The band around the stock path includes the baseline's past errors. The band around the change from baseline does not, because those errors affect both paths equally. "
                "Both bands always reach the scenario's own path, even where most random draws lie on one side of it.",
    }


def ceiling_notes(run: Run, all_views: dict[tuple[str, str], View]) -> list[str]:
    """Say so when surplus barrels would need more room than tanks have ever been seen to hold."""
    out = []
    for (region, product), v in all_views.items():
        if region != "US" and v.gap.max() > RECOVERED:
            top, most = float((v.level + v.gap).max()), float(run.whole.ceiling[R[region], P[product]])
            if top > most and top > v.level.max():
                out.append(f"{area_name(region)} {FUEL[product]} stocks would reach {volume(top)}, above the highest level since {run.whole.floor_since} ({volume(most)}). In practice, producers and shippers would cut back first.")
    return out


#: Where a shock keeps its size among the assumptions, by the flow it moves. The first one that exists counts.
SIZE_OF = {"runs": ("size", "refining"), "output": ("output", "process", "size"), "imports": ("imports", "share", "size"), "exports": ("exports", "size"), "demand": ("demand", "size"), "field": ("field", "size"),
           "corridor": ("movements", "size")}
LINE_OF = {"output": "refinery_production", "imports": "imports", "exports": "exports", "demand": "product_supplied", "field": "field_production"}


def drivers(run: Run, moves: list[Move]) -> dict[tuple[str, str, str], str]:
    """The assumption that moves each balance line most while the shocks last, by region, product and line."""
    book, until, pull = run.ctx.book.items, run.shocked[1] if run.shocked else run.days, {}

    def add(id: str, line: str, region: str, product: str, volume: float) -> None:
        side = "total_supply" if line == "balancing" or LINES.get(line, -1) > 0 else "total_disposition"
        for where in (region, "US") if line != "net_receipts" else (region,):       # receipts cancel out over the country
            for name in (line, side, "stock_change", "stocks_end", "days_supply"):
                mine = pull.setdefault((where, product, name), {})
                mine[id] = mine.get(id, 0.0) + abs(float(volume))

    for m in moves:
        kind, region, total = m.flow[0], m.flow[1], np.abs(m.change[0][:until]).sum()
        id = PASSED if m.facts.get("passed") else next((i for key in SIZE_OF[kind] if (i := f"shock.{m.shock}.{key}") in book), None)
        if id is None or total < 1e-6:
            continue
        if kind == "corridor":
            for end in m.flow[1:3]:
                add(id, "net_receipts", end, m.flow[3], total)
        elif kind == "runs":
            add(id, "refinery_inputs", region, "CRUDE", total)
            for p, made in m.slate.items():
                add(id, "refinery_production", region, p, np.abs(m.change[0] * made[0])[:until].sum())
        else:
            product = m.flow[2] if len(m.flow) > 2 else "CRUDE"
            add(id, LINE_OF[kind], region, product, total)
            if kind == "demand" and product == "GASOLINE":
                add(id, "ethanol_blended", region, product, total * book[f"ethanol.{region}"].central / 100)
    for x in run.levers:
        used, helped, at = run.main.volumes[x.id][:until, 0].sum(), run.main.helped[x.id][:until, 0].sum(), x.partner or x.region
        if used < 1e-6:
            continue
        if x.type == "runs":
            add(x.limit, "refinery_inputs", at, "CRUDE", used)
            for p, share in x.yields.items():
                add(x.limit, "refinery_production", at, p, used * book[share].central / 100)
        elif x.type in LINE_OF:
            add(x.limit, LINE_OF[x.type], x.region, x.product, used)
            if x.type == "demand" and x.product == "GASOLINE":
                add(x.limit, "ethanol_blended", x.region, x.product, used * book[f"ethanol.{x.region}"].central / 100)
        if x.partner:
            for end in (x.region, x.partner):
                add(x.limit, "net_receipts", end, x.product, helped)
    for (r, p), i in run.main.ledger.cells.items():                                 # tanks at their lowest level leave demand unmet and refineries without crude
        region, floor = PADDS[r], f"floor.{PADDS[r]}.{CORE_PRODUCTS[p]}"
        if (missed := run.main.unmet[:until, i, 0].sum()) > 1e-6:
            add(floor, "unmet_demand", region, CORE_PRODUCTS[p], missed)
        if CORE_PRODUCTS[p] == "CRUDE" and (cut := run.main.runs_cut[:until, r, 0].sum()) > 1e-6:
            add(floor, "refinery_inputs", region, "CRUDE", cut)
            for fuel in FUELS:
                add(floor, "refinery_production", region, fuel, run.main.output_cut[r, P[fuel]][:until, 0].sum())
    return {line: max(mine, key=mine.get) for line, mine in pull.items()}


def overlay(run: Run, numbers: dict[tuple[str, str], dict], tables: list[dict], corridors: list[dict], moves: list[Move]) -> dict:
    """The compact block for the balance strip, the map, the workbook and the region panel."""
    owner = drivers(run, moves)
    changed = {c for c, n in numbers.items() if n["changed"]}
    keep = ("region", "product", "end_change", "end_change_pct", "end_level", "gap", "gap_pct", "gap_date", "gap_level", "cover", "cover_baseline", "unmet")
    balance = []
    for t in tables:
        if (t["region"], t["product"]) in changed:
            rows = {r["id"]: r for r in t["rows"]}
            balance.append({"region": t["region"], "product": t["product"], "opening": rows["stocks_begin"]["scenario"][0], "supply": rows["total_supply"]["scenario"][0],
                            "disposition": rows["total_disposition"]["scenario"][0], "closing": rows["stocks_end"]["scenario"][0],
                            "lines": [{"id": i, "baseline": r["baseline"][0], "scenario": r["scenario"][0], "change": r["change"][0],
                                       "assumption": owner.get((t["region"], t["product"], i)) if abs(r["change"][0]) > (0.0005 if r["unit"] == "MMbbl" else 0.005) else None} for i, r in rows.items()]})
    first = periods(run)[0]
    return {"name": run.scenario.name, "start": first["start"], "end": first["end"], "days": first["days"], "cells": [{k: n[k] for k in keep} for c, n in numbers.items() if c in changed],
            "corridors": [{k: c[k] for k in ("origin", "destination", "product", "baseline", "scenario", "change")} for c in corridors], "balance": balance}


def short_flow(flow: tuple[str, ...]) -> str:
    """The name of a flow in a table: "Gulf Coast to East Coast, distillate"."""
    if flow[0] == "corridor":
        return f"{area_name(flow[1])} to {area_name(flow[2])}, {FUEL[flow[3]]}"
    return flow_name(flow)


def shock_rows(run: Run, moves: list[Move]) -> list[dict]:
    """Each shock with its dates, and what it changes before any response: a volume for each flow."""
    out = []
    for s in run.shocks:
        sign = lambda m: 1 if m.late is None else -1            # late barrels are not lost, so they count as a volume that arrives late
        effects = [{"label": short_flow(m.flow) + ("" if m.late is None else ", late"), "volume": sign(m) * float(m.change[0].sum() / 1000), "peak": sign(m) * float(m.change[0][np.abs(m.change[0]).argmax()])}
                   for m in moves if m.shock == s.id]
        effects = sorted((x for x in effects if abs(x["volume"]) > 0.0005), key=lambda x: -abs(x["volume"]))
        first = run.whole.dates.get_loc(pd.Timestamp(s.start))
        clip = lambda i: day_text(run.whole.dates[min(i, len(run.whole.dates) - 1)])
        out.append({"id": s.id, "type": s.type, "name": SHOCK_NAMES[s.type], "label": describe(s), "enabled": s.enabled, "start": clip(first), "end": clip(first + s.days - 1), "recovered": clip(first + s.days + back_after(s) - 1),
                    "regions": sorted({r for k in ("region", "origin", "destination") if (r := getattr(s, k, None)) in REGIONS}), "product": getattr(s, "product", None), "effects": effects})
    return out


def reading(run: Run, v: View, n: dict, cause: tuple[str, list[dict]], levers: list[dict], scratch: Context) -> dict:
    """What the scenario means for one region and product: the words, the baseline behind them, what would close the gap and what matters most."""
    head, more = sentences(run, v, n, cause[0], levers)
    return {"region": v.region, "product": v.product, "headline": head, "sentences": more, "facts": facts(run, v, n, cause[1], levers), "baseline": baseline_note(run, v), "fixes": what_would_fix_it(v, n, scratch), "sensitivity": sensitivity(run, v)}


def build(repo: Repo, run: Run) -> dict:
    """The full answer to one scenario request. It holds a reading for every region and product, so the screen can move between them without another run."""
    all_views = views(repo, run)
    most = largest(all_views)
    focus = (run.scenario.focus.region, run.scenario.focus.product) if run.scenario.focus else most
    numbers = {c: cell_numbers(run, x) for c, x in all_views.items()}
    spans = periods(run)
    moves = shock_moves(run)
    tables, corridors, production, levers = balance_tables(run, spans), corridor_changes(run), production_effects(run, moves), lever_rows(run)
    cause, scratch = _cause(run, all_views, moves, production) if run.shocked else ("", []), replace(run.ctx, book=Book(run.scenario.overrides), warnings=[])
    readings = {c: reading(run, v, numbers[c], cause, levers, scratch) for c, v in all_views.items()}
    here = readings[focus]
    place = lambda c: {"region": c[0], "product": c[1], "region_name": REGIONS[c[0]].name, "product_name": PRODUCTS[c[1]].name}
    unknown = [f"You changed an assumption that this scenario does not use: {i}." for i in run.ctx.book.unknown]
    dates = run.whole.dates[: run.scenario.horizon_days + 1]
    line = rounded
    return {
        "scenario": run.scenario.model_dump(mode="json"), "headline": here["headline"], "sentences": here["sentences"], "focus": place(focus), "largest": place(most),
        "baseline": here["baseline"], "dates": [day_text(d) for d in dates], "readings": list(readings.values()),
        "shocks": shock_rows(run, moves), "window": {k: spans[0][k] for k in ("start", "end", "days")} if run.shocked else None,
        "paths": [{"region": r, "product": p, "unit": "MMbbl", "changed": x.changed, "baseline": line(x.level), "scenario": line(x.level + x.gap), "no_response": line(x.level + x.quiet), "low": line(x.low), "high": line(x.high),
                   "change": line(x.gap), "change_low": line(x.gap_low), "change_high": line(x.gap_high), "normal_low": line(x.normal["min"]), "normal_high": line(x.normal["max"]), "normal": line(x.normal["avg"])}
                  for (r, p), x in all_views.items()],
        "cells": list(numbers.values()), "periods": [{k: s[k] for k in ("id", "label", "start", "end", "days")} for s in spans], "balances": tables, "corridors": corridors, "production": production,
        "downstream": downstream(run, production),
        "responses": levers, "fixes": here["fixes"], "sensitivity": here["sensitivity"], "assumptions": assumption_rows(run.ctx.book), "band": band_note(run) if run.many is not None else None,
        "accounting": {"closes": run.accounting.closes, "largest_error": run.accounting.stocks_mmbbl, "largest_receipts_error": run.accounting.receipts_kbd, "checked": run.accounting.checked, "at_sea": run.main.at_sea,
                       "note": f"BARREL rebuilt {run.accounting.checked:,} closing stocks from their opening stock and balance lines. Net receipts add up to zero over the five regions on every day."},
        "overlay": overlay(run, numbers, tables, corridors, moves), "warnings": [*run.ctx.warnings, *ceiling_notes(run, all_views), *unknown], "limits": limits(run),
        "data_class": DataClass.SCENARIO.value,
    }
