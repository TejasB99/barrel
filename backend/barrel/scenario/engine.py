"""Runs a scenario: the baseline, plus shocks, plus responses, day by day.

The accounting rule is simple and exact. For every region, product and day:

    closing stocks = opening stocks + supply lines - disposition lines + unmet demand

Stocks are never moved directly. Every change goes through :class:`Ledger` as a change to a named
balance line, so each barrel gained or lost has a line that explains it. After the run,
:func:`reconcile` rebuilds every closing stock from those lines and returns the largest difference.

All cases run at the same time: the central case, the same case with no response, each
assumption alone at its low and high value, and the random draws behind the 80% band.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from ..core.taxonomy import CORE_PRODUCTS, PADDS, DataClass
from ..store.repo import Repo
from .baseline import LINES, Baseline, get_baseline, model_stamp, once
from .evidence import has_process_model, plain_date, shared_losses
from .responses import PACE, PACE_DAYS, Cell, Lever, compile_response, suggest
from .shocks import FUEL, FUELS, PLACE, Book, Cases, Context, Maker, MarketResponse, Move, P, R, Scenario, Timing, area_name, as_used, at_its_plant, back_after, compile_shock, cuts_refining, met_twice, resolve, short_names, show

CRUDE = P["CRUDE"]
SHAPE = (len(PADDS), len(CORE_PRODUCTS))
CELLS: tuple[Cell, ...] = tuple((r, p) for r in PADDS for p in CORE_PRODUCTS)
Index = tuple[int, int]         # region and product positions
RUNS, OUTPUT, ETHANOL = "refinery_inputs", "refinery_production", "ethanol_blended"
GASOLINE = P["GASOLINE"]
SHORT = 1e-4                    # MMbbl. A shortage begins when stocks are further below baseline than this
LOOK, SETTLE = 90, 30           # the room for a response comes from average flows over at least 90 days, and up to 30 days after the last recovery
PART = 1_000_000                # numbers in one [day, cell, case] array. A run of many cases goes in parts of about this size


# ---------------------------------------------------------------------------
# The ledger
# ---------------------------------------------------------------------------
class Ledger:
    """Changes from baseline, line by line, for every case.

    ``net`` holds the effect on stocks in MMbbl as [day, cell, case]. With ``detail`` the ledger
    also keeps each balance line and each corridor in kb/d, for the balance tables and the
    accounting check. Without it, a ledger can follow a few cells and leave out the rest.
    """

    def __init__(self, cells: list[Index], days: int, cases: int, detail: bool):
        self.cells = {c: i for i, c in enumerate(cells)}
        self.days, self.cases, self.detail = days, cases, detail
        self.net = np.zeros((days, len(cells), cases))
        self.lines: dict[str, np.ndarray] = {}
        self.corridors: dict[tuple[int, int, int], np.ndarray] = {}
        self.plants: dict[tuple[str, int, int], np.ndarray] = {}        # refinery runs, output and ethanol, which can fall to zero and no further

    def post(self, line: str, r: int, p: int, change: np.ndarray, day: int | slice = slice(None)) -> None:
        """Add ``change`` in kb/d, as [day, case] or as one value per case for a single day."""
        if (r, p) not in self.cells and not self.detail:
            return
        self.net[day, self.cells[r, p]] += LINES[line] * change / 1000.0
        if line in {RUNS, OUTPUT, ETHANOL}:
            if (line, r, p) not in self.plants:
                self.plants[line, r, p] = np.zeros((self.days, self.cases))
            self.plants[line, r, p][day] += change
        if self.detail:
            if line not in self.lines:
                self.lines[line] = np.zeros((self.days, *SHAPE, self.cases))
            self.lines[line][day, r, p] += change

    def still(self, line: str, r: int, p: int, day: int | slice, baseline: float | np.ndarray) -> np.ndarray:
        """What refineries still run or make, or the ethanol still blended, after the shocks and the responses so far."""
        change = self.plants.get((line, r, p))
        return np.maximum(baseline + (np.zeros(self.cases) if change is None else change[day]), 0.0)

    def blend(self, r: int, change: np.ndarray, share: np.ndarray, usual: np.ndarray, day: int | slice = slice(None)) -> None:
        """Ethanol that goes with a change in gasoline demand. ``share`` is in percent and ``usual`` is the baseline's ethanol."""
        self.post(ETHANOL, r, GASOLINE, np.maximum(change * share / 100.0, -self.still(ETHANOL, r, GASOLINE, day, usual)), day)

    def ship(self, origin: int, destination: int, p: int, change: np.ndarray, day: int | slice = slice(None)) -> None:
        """Change a movement between two regions. What one end gains the other end loses."""
        self.post("net_receipts", destination, p, change, day)
        self.post("net_receipts", origin, p, -change, day)
        if self.detail:
            key = (origin, destination, p)
            if key not in self.corridors:
                self.corridors[key] = np.zeros((self.days, self.cases))
            self.corridors[key][day] += change


# ---------------------------------------------------------------------------
# Shocks
# ---------------------------------------------------------------------------
def carried(base: Baseline, flow: tuple[str, ...], days: int) -> np.ndarray:
    """The baseline volume of one flow by day. A cut cannot take more than this."""
    kind, *rest = flow
    if kind == "corridor":
        o, d, p, mode = rest
        volume = base.corridor(days)[:, R[o], R[d], P[p]]
        return volume if mode == "all" else volume * base.modes[mode][R[o], R[d], P[p]]
    line = {"runs": "refinery_inputs", "field": "field_production", "output": "refinery_production", "imports": "imports", "exports": "exports", "demand": "product_supplied"}[kind]
    return np.maximum(base.flow(line, days)[:, R[rest[0]], P[rest[1]] if len(rest) > 1 else CRUDE], 0.0)


def flow_name(flow: tuple[str, ...]) -> str:
    kind, *rest = flow
    if kind == "corridor":
        return f"{FUEL[rest[2]]} from {PLACE[rest[0]]} to {PLACE[rest[1]]}"
    what = {"runs": "refinery runs", "field": "crude production", "output": f"{FUEL.get(rest[-1], '')} production", "imports": f"{FUEL.get(rest[-1], '')} imports",
            "exports": f"{FUEL.get(rest[-1], '')} exports", "demand": f"{FUEL.get(rest[-1], '')} demand"}[kind]
    return f"{area_name(rest[0])} {what}"


def spread(moves: list[Move], base: Baseline, days: int) -> None:
    """A loss of supply that names no source falls on what the other shocks leave of each source, so that all of it is a loss."""
    whole = lambda flow: (*flow[:4], "all") if flow[0] == "corridor" else flow
    for id in dict.fromkeys(m.shock for m in moves if m.facts.get("spread")):
        mine, others = [m for m in moves if m.shock == id], [m for m in moves if m.shock != id]
        left = []
        for m in mine:
            taken = [x.change for x in others if whole(x.flow) == m.flow]
            if m.flow[0] == "output":                               # lower refinery runs take production as well
                taken += [x.change * x.slate[m.flow[2]] for x in others if x.flow == ("runs", m.flow[1]) and m.flow[2] in x.slate]
            left.append(np.maximum(carried(base, m.flow, days) + sum(np.minimum(x, 0.0) for x in taken), 0.0))
        lost, total = sum(m.change for m in mine), np.maximum(sum(left), 1e-9)
        for m, there in zip(mine, left):
            m.change = lost * there / total


def fit(moves: list[Move], base: Baseline, days: int) -> list[str]:
    """Shrink cuts that add up to more than a flow carries, in proportion. Returns a sentence for each limit that applied.

    A barrel that is lost cannot also arrive late, so delays get what the cuts leave.
    """
    notes = []
    whole = lambda flow: (*flow[:4], "all") if flow[0] == "corridor" else flow
    by_mode = {whole(m.flow) for m in moves if m.flow != whole(m.flow)}
    for key in (lambda flow: flow, whole):                  # first each mode of transport, then the whole corridor
        groups: dict[tuple[str, ...], list[Move]] = {}
        for m in moves:
            if key is not whole or whole(m.flow) in by_mode:
                groups.setdefault(key(m.flow), []).append(m)
        for flow, group in groups.items():
            have = carried(base, flow, days) + sum(np.maximum(m.change, 0.0) for m in group)
            for late in (False, True):
                part = [m for m in group if (m.late is not None) == late]
                cut = -sum(np.minimum(m.change, 0.0) for m in part)
                if not np.any(cut):
                    continue
                share = np.where(cut > have, have / np.maximum(cut, 1e-12), 1.0)
                if share.min() < 1.0:
                    for m in part:
                        m.change = np.where(m.change < 0, m.change * share, m.change)
                    notes += _limit_note(flow, cut, have, share, late)
                have = np.maximum(have - cut, 0.0)
    return list(dict.fromkeys(notes))


def fit_output(moves: list[Move], base: Baseline, days: int) -> list[str]:
    """No region loses more of a fuel than it makes. EIA's yields can ask for a little more when nearly all runs stop, because output in the balance is net of blending."""
    notes = []
    for region in dict.fromkeys(m.flow[1] for m in moves if m.slate):
        for p in FUELS:
            flow = ("output", region, p)
            runs, units = [m for m in moves if m.flow == ("runs", region) and p in m.slate], [m for m in moves if m.flow == flow]
            cut = -sum(np.minimum(m.change * m.slate[p], 0.0) for m in runs) - sum(np.minimum(m.change, 0.0) for m in units)
            have = carried(base, flow, days) + sum(np.maximum(m.change, 0.0) for m in units)
            share = np.where(cut > have, have / np.maximum(cut, 1e-12), 1.0)
            if share.min() >= 1.0:
                continue
            for m in runs:
                m.slate = {**m.slate, p: m.slate[p] * share}
            for m in units:
                m.change = np.where(m.change < 0, m.change * share, m.change)
            notes += _limit_note(flow, cut, have, share)
    return notes


def _limit_note(flow: tuple[str, ...], cut: np.ndarray, have: np.ndarray, share: np.ndarray, late: bool = False) -> list[str]:
    """A sentence about the day on which a limit matters most in the central case, if it matters there."""
    if (share[0] >= 0.9995).all():
        return []
    day = int(np.argmin(share[0]))
    asked, there = (show(round(float(x[day] if x.ndim == 1 else x[0, day]))) for x in (cut, have))
    if late:
        return [f"The shocks would delay {asked} kb/d of {flow_name(flow)}, but only {there} kb/d is there to delay. BARREL stops the delay there."]
    return [f"The shocks would cut {flow_name(flow)} by {asked} kb/d, but the baseline carries only {there}. BARREL stops the cut there."]


PASSED, PASSED_AFTER, EXPORTS_FIRST = "loss.passed_on", "loss.passed_on_after", "loss.exports_first"


def add_passed_on(ctx: Context) -> None:
    """How much of a refinery loss reaches the buyers, which of them lose more, and when."""
    found = shared_losses(ctx.repo)
    cls, episodes = (DataClass.ESTIMATED, f"In {len(found.tanks)} large losses of Gulf Coast refining since {found.first}, ") if found else (DataClass.SCENARIO, "")
    seen = f"{episodes}the region's own tanks covered between {'none' if found.least < 0.5 else f'{found.least:.0f}%'} and {found.most:.0f}% of the missing fuel over two months. " if found else ""
    ctx.book.add(PASSED, "Lost refinery output shared with buyers", "%", 100.0, 80.0, 100.0, cls=cls, group="refining", in_band=False, bounds=(0, 100),
                 basis=f"At 100%, every buyer goes short, and the region's own tanks cover only the part of local demand. At 0% they cover the whole loss. {seen}"
                       "In practice contracts decide who gets less. The range only shows how much the result depends on this.")
    times = sorted(found.exports.values()) if found else [1.0, 2.0, 4.0]
    ctx.book.add(EXPORTS_FIRST, "How much harder a shared loss hits exports than other regions", "times", float(np.median(times)), times[0], times[-1], cls=cls, group="refining", bounds=(0, 20),
                 basis=(f"{episodes}exports fell {times[0]:.1f} to {times[-1]:.1f} times as much as shipments to other regions, both in percent. The median is {np.median(times):.1f}. " if found else "BARREL's assumption: exports fall twice as much, in percent. ")
                       + "At 1, both fall by the same percentage.")
    ctx.book.add(PASSED_AFTER, "Days until buyers get less", "days", 7.0, 0.0, 18.0, cls=DataClass.SCENARIO, group="refining", bounds=(0, 90),
                 basis="BARREL's assumption: barrels already on their way still arrive, and cargoes already sold usually load. Until then the region's own tanks cover the whole loss. "
                       "By pipeline from Houston, the fastest trip to Atlanta takes about 7 days, and the average trip to New York Harbor 18.5 days.")


def pass_on(moves: list[Move], base: Baseline, days: int, cases: Cases) -> list[Move]:
    """The refinery output that is lost, taken from buyers some days later.

    Local demand keeps its part of the loss, which the region's own tanks cover. Shipments to other regions fall by theirs,
    in proportion to their baseline size, and exports fall harder. The split is the one that ``results.downstream`` shows.
    """
    asked: dict[tuple[str, ...], list[tuple[str, np.ndarray]]] = {}             # flow -> what each shock takes from this buyer
    for m in moves:
        if m.flow[0] == "runs":
            made = {p: m.change * share for p, share in m.slate.items()}
        elif m.flow[0] == "output" and "unit" in m.facts:           # one product of a unit outage
            made = {m.flow[2]: m.change}
        else:
            continue
        for p, change in made.items():
            lost = later(np.minimum(change, 0.0), cases[PASSED_AFTER]) * cases[PASSED] / 100.0          # keep it even if it is zero, so that every run follows the same regions and products
            others = weights(base, m.flow[1], p, days, cases[EXPORTS_FIRST])
            total = np.maximum(carried(base, ("demand", m.flow[1], p), days) + sum(others.values()), 1e-9)
            for flow, weight in others.items():
                asked.setdefault(flow, []).append((m.shock, lost * weight / total))
    out = []
    for flow, parts in asked.items():
        # A closed port or pipeline keeps barrels back as well. They count towards the buyer's part, so nobody goes without them twice.
        kept = sum((np.minimum(m.change, 0.0) for m in moves if m.flow[:4] == flow[:4]), np.zeros((1, days)))
        whole = sum(part for _, part in parts)
        beyond = np.maximum.accumulate(np.maximum(np.cumsum(kept - whole, axis=1), 0.0), axis=1)
        share = np.diff(beyond, axis=1, prepend=0.0) / np.maximum(-whole, 1e-12)
        out += [Move(shock, flow, part * share, facts={"passed": True}) for shock, part in parts]
    return out


def weights(base: Baseline, region: str, product: str, days: int, exports: float | np.ndarray) -> dict[tuple[str, ...], np.ndarray]:
    """How a shared loss splits over the buyers outside a region: the volume of each baseline flow, and ``exports`` times that volume for buyers abroad. Local demand counts with its volume."""
    flows = {("exports", region, product): exports} | {("corridor", region, d, product, "all"): 1.0 for d in PADDS if d != region}
    return {flow: volume * times for flow, times in flows.items() if (volume := carried(base, flow, days)).max() > 0.05}


def moves_of(ctx: Context, makers: list[Maker], cases: Cases) -> tuple[list[Move], list[str]]:
    """What the shocks change in every case, after the limits of each flow. Also returns a sentence for each limit that applied."""
    moves = [m for make in makers for m in make(cases)]
    notes = met_twice(ctx, cases)
    if any(m.facts.get("spread") for m in moves):                   # the shocks that name their flow come first, with their own limits
        named = [m for m in moves if not m.facts.get("spread")]
        notes += fit(named, ctx.base, ctx.days) + fit_output(named, ctx.base, ctx.days)
        spread(moves, ctx.base, ctx.days)
    notes += fit(moves, ctx.base, ctx.days) + fit_output(moves, ctx.base, ctx.days)
    if PASSED in cases.values:
        moves += pass_on(moves, ctx.base, ctx.days, cases)
        notes += fit(moves, ctx.base, ctx.days)
    return moves, list(dict.fromkeys(notes))


def later(cut: np.ndarray, late: np.ndarray) -> np.ndarray:
    """The same barrels, ``late`` days later. A part day splits between two dates, so no volume is lost."""
    whole = np.floor(late).astype(int)
    source = np.arange(cut.shape[1])[None, :] - whole

    def at(day: np.ndarray) -> np.ndarray:
        return np.where(day >= 0, np.take_along_axis(cut, np.maximum(day, 0), axis=1), 0.0)

    part = late - whole
    return at(source) * (1 - part) + at(source - 1) * part


def touched(moves: list[Move], levers: list[Lever]) -> list[Index]:
    """Every region and product that this scenario can change."""
    out: set[Index] = set()
    for m in moves:
        kind, *rest = m.flow
        if kind == "corridor":
            out |= {(R[rest[0]], P[rest[2]]), (R[rest[1]], P[rest[2]])}
        else:
            out.add((R[rest[0]], P[rest[1]] if len(rest) > 1 else CRUDE))
            out |= {(R[rest[0]], P[p]) for p in m.slate}
    for x in levers:
        out.add((R[x.region], P[x.product]))
        if x.partner:
            out.add((R[x.partner], P[x.product]))
        if x.type == "runs":
            out |= {(R[x.partner or x.region], P[p]) for p in CORE_PRODUCTS}
    # A crude shortage cuts runs, and with them every fuel.
    return sorted(out | {(r, P[p]) for r, c in out if c == CRUDE for p in FUELS})


def post_shocks(ledger: Ledger, moves: list[Move], cases: Cases, base: Baseline) -> float:
    """Enter every shock in the ledger. Returns the delayed volume that is still at sea at the end, in MMbbl (central case)."""
    at_sea = 0.0
    for m in moves:
        kind, *rest = m.flow
        change = m.change.T
        if kind == "corridor":
            ledger.ship(R[rest[0]], R[rest[1]], P[rest[2]], change)
        elif kind == "runs":
            ledger.post("refinery_inputs", R[rest[0]], CRUDE, change)
            for p, made in m.slate.items():
                ledger.post("refinery_production", R[rest[0]], P[p], change * made.T)
        elif kind == "demand":
            r, p = R[rest[0]], P[rest[1]]
            ledger.post("product_supplied", r, p, change)
            if rest[1] == "GASOLINE":                       # ethanol blended at the terminal meets part of any change in demand
                ledger.blend(r, change, cases[f"ethanol.{rest[0]}"].T, base.flow(ETHANOL, ledger.days)[:, r, p][:, None])
        else:
            line = {"field": "field_production", "output": "refinery_production", "imports": "imports", "exports": "exports"}[kind]
            r, p = R[rest[0]], P[rest[1]] if len(rest) > 1 else CRUDE
            ledger.post(line, r, p, change)
            if m.late is not None:
                back = later(-m.change, m.late)
                ledger.post(line, r, p, back.T)
                at_sea += float(-(m.change[0].sum() + back[0].sum())) / 1000.0
    return at_sea


# ---------------------------------------------------------------------------
# One pass over the days
# ---------------------------------------------------------------------------
@dataclass
class Sim:
    """Results of one pass. Arrays are [day, cell, case] unless they say otherwise."""

    ledger: Ledger
    gap: np.ndarray                         # stocks minus baseline in MMbbl, with day 0 first
    error: np.ndarray | None                # baseline minus the path drawn for each case, or None if every case uses the baseline
    unmet: np.ndarray                       # kb/d
    runs_cut: np.ndarray                    # crude runs lost because crude ran out, kb/d [day, region, case]
    output_cut: dict[Index, np.ndarray]     # and the fuels that were not made for that reason, kb/d [day, case]
    volumes: dict[str, np.ndarray]          # lever -> kb/d on its own line [day, case]: crude for refinery runs
    helped: dict[str, np.ndarray]           # lever -> kb/d of the product that was short [day, case]
    at_sea: float


BASELINE_ERROR = "baseline.error"


def add_baseline_error(book: Book) -> str:
    return book.add(BASELINE_ERROR, "Weight of the baseline's own error in the band", "times", 1.0, cls=DataClass.ESTIMATED, group="baseline", bounds=(0, 3),
                    basis="1 uses the errors that this baseline method made from the same time of year since 2010. 0 leaves them out, so that the band shows only the scenario's own assumptions.")


def floors(base: Baseline, cases: Cases, cells: list[Index]) -> np.ndarray:
    """The lowest possible stocks in every case, [cell, case]: the scenario's own assumption, or the lowest level on record where it has none."""
    return np.stack([cases.values.get(f"floor.{PADDS[r]}.{CORE_PRODUCTS[p]}", np.full(cases.count, base.floor[r, p])) for r, p in cells])


def path_errors(base: Baseline, cases: Cases, days: int, cells: list[Index], floor: bool = True) -> np.ndarray | None:
    """One past baseline error for each random draw: [day, cell, draw]. A draw uses the same past start for every cell, so errors that came together stay together.

    With ``floor``, no error takes the baseline below the lowest possible stocks. Without it, the errors are as they were.
    """
    episodes = base.past_errors(days)
    if not cases.draws or not len(episodes) or not cells:
        return None
    pick = np.minimum((cases.uniform("baseline error") * len(episodes)).astype(int), len(episodes) - 1)
    weekly = np.stack([episodes[:, :, r, p].T for r, p in cells], axis=1)           # [week, cell, episode]
    drawn = np.take(base.by_day(weekly, days), pick, axis=2) * cases.values[BASELINE_ERROR][cases.first_draw:]
    if floor:
        level = np.stack([base.stocks[: days + 1, r, p] for r, p in cells], axis=1)[:, :, None]
        drawn = np.minimum(drawn, np.maximum(level - floors(base, cases, cells)[:, cases.first_draw :], 0.0))
    return drawn


def simulate(ctx: Context, makers: list[Maker], levers: list[Lever], cases: Cases, detail: bool) -> Sim:
    """Work out every case: the shocks, the day on which each response can start, and then every day in turn."""
    moves, notes = moves_of(ctx, makers, cases)
    for note in notes:
        ctx.warn(note)
    cells = touched(moves, levers)
    return _play(ctx, moves, cases, cells, detail, levers, _starts(ctx, moves, cases, cells, levers))


@dataclass
class Many:
    """Stocks in every case, with the arrays of :class:`Sim`."""

    gap: np.ndarray
    error: np.ndarray | None


def every_case(ctx: Context, makers: list[Maker], levers: list[Lever], cases: Cases, cells: int) -> Many:
    """Stocks in every case, some of the cases at a time. All of them at once can need more memory than a laptop has free."""
    gap, error = np.zeros((ctx.days + 1, cells, cases.count)), None
    edges = np.linspace(2, cases.count, max(round(gap.size / PART), 1) + 1).astype(int)
    for first, last in zip(edges[:-1], edges[1:]):
        sim = simulate(ctx, makers, levers, cases.part(first, last), detail=False)
        gap[:, :, :2], gap[:, :, first:last] = sim.gap[:, :, :2], sim.gap[:, :, 2:]
        if sim.error is not None:
            error = np.zeros_like(gap) if error is None else error
            error[:, :, first:last] = sim.error[:, :, 2:]
    return Many(gap, error)


def shortfall(sim: Sim, r: int, p: int) -> np.ndarray:
    """Stocks minus baseline with every missing barrel counted, [day, case]: also demand that goes unmet and crude that refineries cannot run."""
    i = sim.ledger.cells[r, p]
    missed = sim.unmet[:, i] + (sim.runs_cut[:, r] if p == CRUDE else 0.0)
    return sim.gap[1:, i] - np.cumsum(missed, axis=0) / 1000.0


def _starts(ctx: Context, moves: list[Move], cases: Cases, cells: list[Index], levers: list[Lever]) -> dict[str, np.ndarray]:
    """The day on which each response begins to count its delay, in every case.

    That is the first day of the shortage that it answers, worked out with no response at all. With BARREL's own delay, a
    response also waits until no shock holds its flow down. A longer shock therefore delays it in the cases that test one.
    """
    if not levers:
        return {}
    wanted = {(R[x.region], P[x.product]) for x in levers}
    places = {r for r, _ in wanted}
    quiet = _play(ctx, moves, cases, [c for c in cells if c in wanted or (c[1] == CRUDE and c[0] in places)], False, [], {})
    out = {}
    for x in levers:
        short = shortfall(quiet, R[x.region], P[x.product]) < -SHORT
        out[x.id] = np.where(short.any(axis=0), short.argmax(axis=0), 0)
        for flow in x.waits:
            out[x.id] = np.maximum(out[x.id], _held_until(moves, flow, cases.count) + 1)
    return out


def _held_until(moves: list[Move], flow: tuple, cases: int) -> np.ndarray:
    """The last day on which a shock holds a flow down, in every case, or -1. For exports, the last day on which it holds them up."""
    last = np.full(cases, -1)
    for m in moves:
        if m.flow[:4] == flow and not m.facts.get("open"):
            held = m.change > 1e-9 if flow[0] == "exports" else m.change < -1e-9
            last = np.maximum(last, np.where(held.any(axis=1), held.shape[1] - 1 - held[:, ::-1].argmax(axis=1), -1))
    return last


def _play(ctx: Context, moves: list[Move], cases: Cases, cells: list[Index], detail: bool, levers: list[Lever], starts: dict[str, np.ndarray]) -> Sim:
    """Every day in turn, for the regions and products in ``cells``."""
    base, days = ctx.base, ctx.days
    ledger = Ledger(cells, days, cases.count, detail)
    at_sea = post_shocks(ledger, moves, cases, base)

    # The floor is the lowest level on record, or the lowest that the case's own baseline has reached by that day if that is lower.
    path = np.stack([base.stocks[: days + 1, r, p] for r, p in cells], axis=1)[:, :, None] if cells else np.zeros((days + 1, 0, 1))
    drawn = path_errors(base, cases, days, cells)
    error = None
    if drawn is not None:
        error = np.zeros((days + 1, len(cells), cases.count))
        error[:, :, cases.first_draw:] = drawn
        path = path - error
    if cells:
        room = np.minimum(floors(base, cases, cells), np.minimum.accumulate(path[1:], axis=0)) - path[1:]       # how far each day may fall below baseline, zero or negative
        fall = np.stack([base.still_to_fall[1 : days + 1, r, p] for r, p in cells], axis=1)[:, :, None]
        spare = np.minimum(room + fall, 0.0)                                        # the same for the low point still to come, on the last day of the scenario or after it
    crews = _Crews(ctx, levers, starts, cases, ledger, moves)

    gap = np.zeros((days + 1, len(cells), cases.count))
    unmet, runs_cut, output_cut = np.zeros((days, len(cells), cases.count)), np.zeros((days, len(PADDS), cases.count)), {}
    crude = [(i, r) for i, (r, p) in enumerate(cells) if p == CRUDE]
    fuels = [i for i, (_, p) in enumerate(cells) if p != CRUDE]
    slates = {r: {P[p]: cases.values[f"yield.{PADDS[r]}.{p}"] / 100.0 for p in FUELS} for _, r in crude}
    runs, output = base.flow(RUNS, days)[:, :, CRUDE], base.flow(OUTPUT, days)
    for t in range(days if cells else 0):
        crews.work(t, gap[t], spare[t])
        for i, r in crude:                                                          # no crude, no runs, no products
            missing = np.maximum(room[t, i] - gap[t, i] - ledger.net[t, i], 0.0) * 1000.0
            if missing.any():
                cut = np.minimum(missing, ledger.still(RUNS, r, CRUDE, t, runs[t, r]))
                for p, made in slates[r].items():
                    lost = np.minimum(cut * made, ledger.still(OUTPUT, r, p, t, output[t, r, p]))
                    ledger.post(OUTPUT, r, p, -lost, t)
                    if (r, p) not in output_cut:
                        output_cut[r, p] = np.zeros((days, cases.count))
                    output_cut[r, p][t] = lost
                ledger.post(RUNS, r, CRUDE, -cut, t)
                runs_cut[t, r], unmet[t, i] = cut, missing - cut
        level = gap[t] + ledger.net[t]
        unmet[t, fuels] = np.maximum(room[t, fuels] - level[fuels], 0.0) * 1000.0
        gap[t + 1] = level + unmet[t] / 1000.0
    return Sim(ledger, gap, error, unmet, runs_cut, output_cut, crews.volumes, crews.helped, at_sea)


class _Crews:
    """The levers at work, one day at a time.

    Each lever has a line of its own in the balance: imports, exports, demand, receipts or crude runs. ``each`` is how
    much that line has to move for every barrel of the product that is short.
    """

    def __init__(self, ctx: Context, levers: list[Lever], starts: dict[str, np.ndarray], cases: Cases, ledger: Ledger, moves: list[Move]):
        self.ledger, self.cases, self.ethanol = ledger, cases, ctx.base.flow(ETHANOL, ctx.days)[:, :, GASOLINE]
        self.volumes = {x.id: np.zeros((ctx.days, cases.count)) for x in levers}
        self.helped = {x.id: np.zeros((ctx.days, cases.count)) for x in levers}
        answers, c, day = np.ones(cases.count), cases.values, np.arange(ctx.days)[:, None]
        answers[Cases.QUIET] = 0.0                          # this case shows the shock with no response
        self.pace = 1.0 - (1.0 - c[PACE] / 100.0) ** (1.0 / PACE_DAYS) if PACE in c else 1.0            # the part of a gap that closes in one day
        self.size, self.each, self.takes = {}, {}, {}
        self.groups: dict[Index, list[Lever]] = {}
        for x in levers:
            # The most a lever can do on each day: nothing before its delay ends, then a build-up to its limit, until its longest run is over.
            nth = day - starts[x.id] - c[x.delay] + 1       # 1 on its first day at work
            self.size[x.id] = c[x.limit] * np.where(nth <= x.days, np.clip(nth / np.maximum(c[x.ramp], 1.0), 0.0, 1.0), 0.0) * answers
            self.each[x.id] = _each(x, c)
            self.takes[x.id] = _takes(x, self.each[x.id])
            self.groups.setdefault((R[x.region], P[x.product]), []).append(x)
        self.on = {id: size.any(axis=1) for id, size in self.size.items()}
        # What is left of each flow that a lever can shrink, after the shocks.
        self.left: dict[tuple, np.ndarray] = {}
        for flow in dict.fromkeys(source for takes in self.takes.values() for source in takes if source[0] != "tank"):
            change = sum((m.change.T for m in moves if (m.flow[:4] if m.flow[0] == "corridor" else m.flow) == flow), np.zeros((ctx.days, cases.count)))
            self.left[flow] = np.maximum(carried(ctx.base, (*flow, "all") if flow[0] == "corridor" else flow, ctx.days)[:, None] + change, 0.0)

    def work(self, t: int, opening: np.ndarray, spare: np.ndarray) -> None:
        """Use each lever up to its limit, and no further than the shortage needs.

        Levers with a size of the user's own come first, and work until the gap is closed. The others then close a part of
        what is left, at the pace of past losses. ``spare`` is how far stocks may fall below baseline without reaching the
        floor today or at the low point that the baseline still has ahead. A region that helps another keeps enough for its
        own low point.
        """
        for (r, p), crew in self.groups.items():
            i = self.ledger.cells[r, p]
            for told, pace in ((True, 1.0), (False, self.pace)):
                ready = [x for x in crew if x.told == told and self.on[x.id][t]]
                if not ready:
                    continue
                need = np.maximum(-opening[i] - self.ledger.net[t, i], 0.0) * 1000.0 * pace
                if not need.any():
                    continue
                offers = self._offers(ready, t, opening, spare)
                share = np.minimum(1.0, need / np.maximum(sum(offers), 1e-12))
                for x, offer in zip(ready, offers):
                    self._deliver(x, t, r, p, offer * share)

    def _offers(self, ready: list[Lever], t: int, opening: np.ndarray, spare: np.ndarray) -> list[np.ndarray]:
        """The most each lever can add today, in barrels of the product that is short. Levers that draw on the same barrels share them out, so no barrel counts twice."""
        c = self.cases.values
        offers = [self.size[x.id][t] / self.each[x.id] for x in ready]
        offers = [np.minimum(offer, c[x.route]) if x.route else offer for x, offer in zip(ready, offers)]
        for source in dict.fromkeys(source for x in ready for source in self.takes[x.id]):
            asked = sum(offer * self.takes[x.id].get(source, 0.0) for x, offer in zip(ready, offers))
            if source[0] == "tank":                         # the region that helps never goes below its own floor
                i = self.ledger.cells[R[source[1]], P[source[2]]]
                have = np.maximum(opening[i] + self.ledger.net[t, i] - spare[i], 0.0) * 1000.0
            else:
                have = self.left[source][t]
            share = np.where(asked > have, have / np.maximum(asked, 1e-12), 1.0)
            offers = [offer * share if source in self.takes[x.id] else offer for x, offer in zip(ready, offers)]
        return offers

    def _deliver(self, x: Lever, t: int, r: int, p: int, volume: np.ndarray) -> None:
        book, c, own = self.ledger, self.cases.values, volume * self.each[x.id]
        if x.type == "imports":
            book.post("imports", r, p, own, t)
        elif x.type == "exports":
            book.post("exports", r, p, -own, t)
        elif x.type == "demand":
            book.post("product_supplied", r, p, -own, t)
            if x.product == "GASOLINE":
                book.blend(r, -own, c[f"ethanol.{x.region}"], self.ethanol[t, r], t)
        elif x.type == "runs":
            at = R[x.partner or x.region]
            book.post(RUNS, at, CRUDE, own, t)
            for fuel, i in x.yields.items():
                book.post(OUTPUT, at, P[fuel], own * c[i] / 100.0, t)
        if x.partner:
            o = R[x.partner]
            book.ship(r, o, p, -volume, t) if x.less else book.ship(o, r, p, volume, t)
        for source, each in self.takes[x.id].items():
            if source in self.left:
                self.left[source][t] = np.maximum(self.left[source][t] - volume * each, 0.0)
        self.volumes[x.id][t], self.helped[x.id][t] = own, volume


def _each(x: Lever, c: dict[str, np.ndarray]) -> np.ndarray | float:
    """How far a lever moves its own line for each barrel that it adds: crude for a barrel of fuel, or gasoline demand of which ethanol covers a part."""
    if x.type == "runs":
        return 1.0 / np.maximum(c[x.yields[x.product]] / 100.0, 1e-9)
    if x.type == "demand" and x.product == "GASOLINE":
        return 1.0 / np.maximum(1.0 - c[f"ethanol.{x.region}"] / 100.0, 1e-9)
    return 1.0


def _takes(x: Lever, each: np.ndarray | float) -> dict[tuple, np.ndarray | float]:
    """Where a lever's barrels come from: a flow that it makes smaller or the tanks of the region that helps, with the barrels it takes from there for each barrel that it adds."""
    out: dict[tuple, np.ndarray | float] = {}
    if x.partner and x.less:
        out["corridor", x.region, x.partner, x.product] = 1.0
    if x.type in {"exports", "demand"}:
        out[x.type, x.region, x.product] = each
    elif x.type == "receipts":
        out["tank", x.partner, x.product] = 1.0
    elif x.type == "runs":
        out["tank", x.partner or x.region, "CRUDE"] = each
    return out


# ---------------------------------------------------------------------------
# The accounting check
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Accounting:
    stocks_mmbbl: float             # largest gap between a closing stock and the one rebuilt from its lines
    receipts_kbd: float             # largest sum of net receipts over the five regions, which should be zero
    checked: int                    # closing stocks rebuilt

    @property
    def closes(self) -> bool:
        return max(self.stocks_mmbbl, self.receipts_kbd / 1000.0) < 1e-6


def line_changes(sim: Sim, days: int) -> dict[str, np.ndarray]:
    """Every balance line's change from baseline as [day, region, product, case] in kb/d. Lines that did not move are absent."""
    unmet = np.zeros((days, *SHAPE, sim.ledger.cases))
    for (r, p), i in sim.ledger.cells.items():
        unmet[:, r, p] = sim.unmet[:, i]
    return {**sim.ledger.lines, "unmet_demand": unmet}


def reconcile(sim: Sim, base: Baseline, days: int) -> Accounting:
    """Rebuild every closing stock from the opening stock and the balance lines, and compare it with the run."""
    changes = line_changes(sim, days)
    cases, count = sim.ledger.cases, days * SHAPE[0] * SHAPE[1]
    closing = np.repeat(base.stocks[: days + 1, ..., None], cases, axis=-1)
    for (r, p), i in sim.ledger.cells.items():
        closing[:, r, p] += sim.gap[:, i]
    flow = sum(sign * (base.flow(line, days)[..., None] + changes.get(line, 0.0)) for line, sign in LINES.items())
    flow = flow + base.balancing(days)[..., None] + changes["unmet_demand"]
    stocks = np.abs(closing[:-1] + flow / 1000.0 - closing[1:]).max()
    receipts = np.abs((base.flow("net_receipts", days)[..., None] + changes.get("net_receipts", 0.0)).sum(axis=1)).max()
    return Accounting(float(stocks), float(receipts), count * cases)


# ---------------------------------------------------------------------------
# A whole run
# ---------------------------------------------------------------------------
@dataclass
class Run:
    """A finished run. Its arrays start at the first shock: nothing changes before that."""

    scenario: Scenario              # with ids and dates filled in
    whole: Baseline                 # from the latest report
    base: Baseline                  # from the day before the first shock
    ctx: Context
    days: int                       # days worked out, from the first shock to the horizon
    levers: list[Lever]
    responses: list[MarketResponse] # the responses in use, suggested or chosen
    suggested: bool
    main: Sim                       # the central case and the case with no response, with every line
    many: Many | None               # every case, stocks only
    cases: Cases
    makers: list[Maker]
    accounting: Accounting
    shocked: tuple[int, int] | None # first and last day of the shocks at full size, where day 1 is the first day of ``base``
    shocks: list[Timing]            # every shock with the numbers that the run used, for dates and labels

    @property
    def offset(self) -> int:
        """Days between the latest report and the start of the arrays."""
        return self.base.skipped

    def cell(self, r: int, p: int) -> int | None:
        return self.main.ledger.cells.get((r, p))


def run(repo: Repo, scenario: Scenario, bands: bool = True) -> Run:
    """Run a scenario. Without ``bands`` it works out the central case only, which is much faster."""
    whole = get_baseline(repo)
    scenario = resolve(scenario, whole)
    scenario = scenario.model_copy(update={"shocks": [at_its_plant(repo, s) if s.enabled else s for s in scenario.shocks]})
    shocks = [s for s in scenario.shocks if s.enabled]
    used = [as_used(s, scenario.overrides) for s in scenario.shocks]
    running = [s for s in used if s.enabled]
    base = whole.skip(min(whole.dates.get_loc(pd.Timestamp(s.start)) for s in shocks) - 1) if shocks else whole
    days = scenario.horizon_days - base.skipped
    day_of = lambda s: base.dates.get_loc(pd.Timestamp(s.start))
    shocked = (1, min(max(day_of(s) + s.days - 1 for s in running), days)) if shocks else None
    # The days behind the sizes of responses and the months behind the yields follow the dates that the scenario gives. The horizon does not
    # move them, so that showing more days leaves the first ones alone. Neither does a changed assumption, so that it changes nothing but itself.
    look = max([LOOK, *(day_of(s) + s.days + back_after(s) - 1 + SETTLE for s in shocks)])
    look, season, names = min(look, len(base.dates) - 1), _season(base, shocks), short_names(shocks)

    def compiled(ctx: Context) -> list[Maker]:
        makers = [compile_shock(s, ctx) for s in shocks]
        ctx.pulled = frozenset((s.region, s.product) for s in shocks if s.type == "export_change" and s.size > 0)
        if scenario.share_loss and any(cuts_refining(s) for s in shocks):
            ctx.sharing = frozenset(s.region for s in shocks if cuts_refining(s))
            add_passed_on(ctx)
        return makers

    ctx = Context(repo, base, Book(scenario.overrides), days, season, names, look=look)
    add_baseline_error(ctx.book)
    for s in running:
        if day_of(s) + s.days + back_after(s) - 1 > days:
            ctx.warn(f"{ctx.names[s.id]}: it lasts beyond the end of the scenario, so its full effect does not show. Choose a longer horizon to see it.")
    makers = compiled(ctx)

    # A first pass with no response shows where stocks fall short. It has a context of its own, because it looks at the same days whatever the horizon is.
    ahead = Context(repo, base, Book(scenario.overrides), look, season, names, look=look)
    add_baseline_error(ahead.book)
    short, dry = _shortages(ahead, compiled(ahead))
    ctx.dry, suggested = frozenset(dry), scenario.responses is None
    responses = suggest(ctx, short, dry) if suggested else scenario.responses
    levers = [compile_response(r, ctx) for r in responses if r.enabled]

    _add_floors(ctx, touched(moves_of(ctx, makers, Cases(ctx.book))[0], levers))
    central = Cases(ctx.book)
    main = simulate(ctx, makers, levers, central, detail=True)
    found = Run(scenario, whole, base, ctx, days, levers, responses, suggested, main, None, central, makers, reconcile(main, base, days), shocked, used)
    return with_bands(found) if bands else found


def _season(base: Baseline, shocks: list[Timing]) -> tuple[pd.Timestamp, pd.Timestamp]:
    """First and last day of the refinery losses that yields turn into products, or of all shocks if there are none. Yields differ by month, so no other shock may move these dates, and neither may the horizon."""
    losses = [s for s in shocks if cuts_refining(s) and s.type != "unit_outage"] or shocks
    first = [base.dates.get_loc(pd.Timestamp(s.start)) for s in losses]
    last = max((d + s.days + s.recovery_days - 1 for d, s in zip(first, losses)), default=1)
    return base.dates[min(first, default=1)], base.dates[min(last, len(base.dates) - 1)]


def central(repo: Repo, scenario: Scenario) -> Run:
    """The central case, kept for the latest scenarios. A quick answer, the full one and a comparison all begin with it."""
    asked = {"focus": None, "draws": Scenario.model_fields["draws"].default}                # neither one changes the central case
    key = (scenario.model_copy(update=asked).model_dump_json(), has_process_model(), model_stamp())
    kept = once(repo, "central case", key, lambda: run(repo, scenario, bands=False), keep=3)          # 2 MB each
    return replace(kept, scenario=kept.scenario.model_copy(update={"focus": scenario.focus, "draws": scenario.draws}))


def with_bands(run: Run) -> Run:
    """The same run with each assumption alone at its low and high value, and with the random draws behind the 80% band. The central case does not change."""
    if not run.shocked or not run.scenario.draws:
        return run
    cases = Cases(run.ctx.book, run.scenario.draws)
    return replace(run, cases=cases, many=every_case(run.ctx, run.makers, run.levers, cases, len(run.main.ledger.cells)))


def _shortages(ctx: Context, makers: list[Maker]) -> tuple[dict[Cell, float], set[Cell]]:
    """What the shocks do if nobody responds: the largest shortfall of each cell in MMbbl, and the cells where stocks run dry."""
    moves = moves_of(ctx, makers, Cases(ctx.book))[0]
    _add_floors(ctx, touched(moves, []))
    quiet, short, dry = simulate(ctx, makers, [], Cases(ctx.book), detail=False), {}, set()
    for (r, p), i in quiet.ledger.cells.items():
        worst, cell = float(shortfall(quiet, r, p)[:, 0].min()), (PADDS[r], CORE_PRODUCTS[p])
        if worst < -SHORT:
            short[cell] = -worst
            if quiet.unmet[:, i, 0].sum() + (quiet.runs_cut[:, r, 0].sum() if p == CRUDE else 0.0) > 5.0:
                dry.add(cell)
    return short, dry


def _add_floors(ctx: Context, cells: list[Index]) -> None:
    """The lowest level each affected stock may reach, and yields for regions where crude could run short."""
    base = ctx.base
    for r, p in cells:
        region, product = PADDS[r], CORE_PRODUCTS[p]
        if p == CRUDE:
            ctx.yields(region)
        record, ever = float(base.floor[r, p]), float(base.oldest_low[r, p])
        earlier = f"Before {base.floor_since} they went as low as {ever:.1f}, which is the low value here." if ever < record - 0.05 else "They were never lower before that."
        ctx.book.add(f"floor.{region}.{product}", f"Lowest possible {area_name(region)} {FUEL[product]} stocks", "MMbbl", record, min(ever, record), record, cls=DataClass.DERIVED, group="stocks",
                     basis=f"The lowest on record since {base.floor_since}, on {plain_date(pd.Timestamp(base.floor_date[r, p]))}. {earlier} The least that tanks need in order to work is not public.")
