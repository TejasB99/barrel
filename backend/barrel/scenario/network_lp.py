"""The cheapest way to supply the five regions in one month: a linear programme, solved with HiGHS.

The model
---------
For one product and one month it chooses how much moves along each corridor and how much each region
imports from each part of the world:

    minimise    cost of each trip x barrels moved
                + fuel credits and the price at the origin, for a foreign barrel
                + cost of changing stocks, exports or refinery output + penalty x unmet demand
    subject to  every region receives the net volume it received in the month, plus any demand you add
                no flow is above its limit, and none is below what only that route can deliver
                a region's imports together stay within their highest month, and that counts the ones without a public cost

The month as it happened meets every one of these rules, so the model can never do worse than it. The
gap between the two is what the model does not know: contracts, grades, prices at the origin, timing.

Shadow prices
-------------
Each region's shadow price is the change in total cost for one more barrel of demand there. Read the
other way, it is what one more barrel would save. It is worked out by the solver, then checked by
adding and removing 1 kb/d and solving again. It is a result of this model and not a market price.

Volumes are kb/d and costs $/bbl, so a total is in thousand dollars a day.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, replace
from functools import cache, cached_property

import numpy as np

from ..analytics import flow_data as D
from ..core import host
from ..core.taxonomy import PADDS
from . import logistics as L
from .network_data import CREDITED, LEVERS, TRACE, Arc, Flex, Month, StartPrice, arc_name, entry_lines

EPS = 1e-6
STEP = 1.0                              # kb/d added to demand to check a shadow price
UNMET = 100.0                           # $/bbl. Must be far above every other way to supply a region
ENTRY = {"fuel_credits", "origin"}      # cost lines of a foreign barrel that are not part of its trip
NEAR = {"TR:Canada", "TR:Eastern Canada", "TR:Western Canada", "TR:Mexico"}
#: How far each kind of change sits above the dearest trip in the model, in $/bbl. The model uses the cheapest first.
ABOVE = {"stocks": 5.0, "exports": 10.0, "output": 15.0}
LEVER_REASON = {
    "stocks": "No public price shows what a barrel in tank is worth next month. BARREL puts the cost above every single trip in the model. So stocks change only when trips cannot do the job, or when several in a row would cost more.",
    "exports": "No public figure shows what it costs to break or add an export sale. BARREL puts it above the cost of using stocks.",
    "output": "No public figure shows what it costs a refiner to change its yield for one product. BARREL puts it above the cost of changing exports.",
    "unmet": "A penalty, not a price. It has to be far above every other cost, so the model leaves demand unmet only when nothing else is possible.",
}


@dataclass(frozen=True)
class Edit:
    """The user's own figures for one flow, by id. ``None`` keeps BARREL's figure."""

    id: str
    cost: float | None = None           # $/bbl for the whole trip, without fuel credits and without the price at the origin
    limit: float | None = None          # kb/d
    minimum: float | None = None        # kb/d


@dataclass(frozen=True)
class Settings:
    case: str = "mid"                   # which end of each cost range: low | mid | high
    demand: tuple[tuple[str, float], ...] = ()                  # kb/d added to a region's demand
    edits: tuple[Edit, ...] = ()
    keep_two_way: bool = True           # keep the smaller of two opposite flows, because they serve different places
    committed_pct: float = 0.0          # share of every actual flow that cannot change
    stocks: float | None = None         # $/bbl for each kind of change, or None for BARREL's assumption
    exports: float | None = None
    output: float | None = None
    unmet: float | None = None
    prices: tuple[tuple[str, float], ...] = ()                  # the user's own price of a barrel at a place, $/bbl. A place is a region, or "TR:" and a part of the world
    credits: float | None = None        # $/bbl of fuel credits on an import, or None for the example
    demand_pct: float = 0.0             # the next ones are used by the what-if table
    limit_pct: float = 0.0
    ship_pct: float = 0.0
    recent_imports: bool = False        # imports no higher than in the last 12 months
    hold_imports: bool = False          # leave imports as they were, to see what the routes alone would save
    credits_pct: float = 0.0
    overseas: float = 0.0               # $/bbl on the price of barrels from everywhere but Canada and Mexico


@dataclass(frozen=True)
class Column:
    """One decision: how many kb/d move this way."""

    id: str
    name: str
    cost: float
    low: float
    high: float
    ends: tuple[tuple[str, int], ...]   # regions that gain (+1) or lose (-1) the barrel
    arc: Arc | None = None
    flex: Flex | None = None
    limit_basis: str = ""               # highest | capacity | yours | what_if
    floor_basis: str = ""               # only_way | committed | yours


@dataclass(frozen=True)
class Group:
    """A rule over several flows at once."""

    id: str
    name: str
    kind: str                           # imports: at most | two_way: at least
    members: tuple[int, ...]
    limit: float                        # kb/d for the members
    note: str
    held: float = 0.0                   # kb/d under the same rule without a public cost, which the model does not move

    @property
    def sign(self) -> int:
        return 1 if self.kind == "imports" else -1

    @property
    def whole(self) -> float:
        """The limit on all barrels under the rule, as the screen shows it."""
        return self.limit + self.held


@dataclass(frozen=True)
class Problem:
    month: Month
    settings: Settings
    columns: tuple[Column, ...]
    groups: tuple[Group, ...]
    need: dict[str, float]              # net kb/d that the chosen flows must bring into each region
    lever_costs: dict[str, float]

    @cached_property
    def arrays(self) -> dict:
        n = len(self.columns)
        eq, ub = np.zeros((len(PADDS), n)), np.zeros((len(self.groups), n))
        for j, c in enumerate(self.columns):
            for r, sign in c.ends:
                eq[PADDS.index(r), j] += sign
        for i, g in enumerate(self.groups):
            ub[i, list(g.members)] = g.sign
        return {"c": np.array([c.cost for c in self.columns]), "A_eq": eq, "b_eq": np.array([self.need[r] for r in PADDS]),
                "A_ub": ub if len(ub) else None, "b_ub": np.array([g.sign * g.limit for g in self.groups]) if len(ub) else None,
                "bounds": np.array([(c.low, c.high) for c in self.columns])}

    @cached_property
    def position(self) -> dict[str, int]:
        return {c.id: j for j, c in enumerate(self.columns)}


@dataclass(frozen=True)
class Solution:
    x: np.ndarray                       # kb/d, one for each column
    cost: float                         # thousand dollars a day
    shadow: np.ndarray                  # $/bbl by region: change in cost for one more barrel of demand
    at_limit: np.ndarray                # $/bbl saved by one more barrel of room, by column (zero where the limit does not bind)
    at_floor: np.ndarray                # $/bbl added by the minimum, or by which an unused trip is too dear
    group: np.ndarray                   # $/bbl saved by relaxing each group rule by one barrel
    ms: float


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------
def arc_cost(a: Arc, m: Month, case: str = "mid", ship_pct: float = 0.0) -> float:
    """Cost of one trip in $/bbl. ``ship_pct`` moves the freight of ships and barges only."""
    lift = sum(x.value(m.value, case) for x in a.lines if x.id == "transport") * ship_pct / 100 if a.mode == "marine" else 0.0
    return L.total(a.lines, m.value, case) + lift


def entry_cost(a: Arc, m: Month, case: str = "mid") -> float:
    """The part of a foreign barrel's cost that is not its trip: fuel credits, and its price against the Gulf Coast."""
    return sum(x.value(m.value, case) for x in a.lines if x.id in ENTRY)


def priced(m: Month, s: Settings) -> Month:
    """The month with the user's own prices and fuel credits. A month without any comes back as it is."""
    mine = dict(s.prices)
    if not mine and s.credits is None and not s.credits_pct and not s.overseas:
        return m
    lines = lambda a: entry_lines(m.product, m.value, mine.get(a.origin), s.credits, s.credits_pct, 0.0 if a.origin in NEAR else s.overseas, m.base)
    arcs = tuple(a if a.kind != "import" else replace(a, lines=(*(x for x in a.lines if x.id not in ENTRY), *lines(a))) for a in m.arcs)
    return replace(m, arcs=arcs, prices=m.prices | {k: StartPrice(k, v, "yours", "Your price.", m.prices[k].value) for k, v in mine.items() if k in m.prices})


def lever_costs(m: Month, s: Settings) -> dict[str, float]:
    """What the model pays to change stocks, exports or output, and the penalty for unmet demand."""
    dearest = 5 * math.ceil(max((arc_cost(a, m, s.case, s.ship_pct) for a in m.arcs), default=0.0) / 5)
    out = {k: dearest + step for k, step in ABOVE.items()}
    out["unmet"] = max(UNMET, 2 * out["output"])
    return {k: v if getattr(s, k) is None else float(getattr(s, k)) for k, v in out.items()}


def check_settings(m: Month, s: Settings) -> None:
    if s.case not in L.CASES:
        raise ValueError("Choose the low, mid or high end of the cost ranges.")
    if not 0 <= s.committed_pct <= 100:
        raise ValueError("The committed share must be between 0% and 100%.")
    for what, ids in (("movement", [e.id for e in s.edits]), ("region's demand", [r for r, _ in s.demand])):
        if len(set(ids)) < len(ids):
            raise ValueError(f"Change each {what} only once.")
    names = {a.id: arc_name(a.kind, a.origin, a.destination, a.mode) for a in m.arcs} | {f"imports>{r}": f"all imports to {D.in_text(r)}" for r in PADDS}
    for e in s.edits:
        if e.id not in names:
            raise LookupError(f"There is no movement called {e.id} in this month. Reload the list and try again.")
        if e.id.startswith("imports>") and (e.cost is not None or e.minimum is not None):
            raise ValueError(f"You can set only a limit for {names[e.id]}. Set a cost or a minimum for each origin instead.")
        for label, x in (("cost", e.cost), ("limit", e.limit), ("minimum", e.minimum)):
            if x is not None and not (math.isfinite(x) and 0 <= x <= 1e5):
                raise ValueError(f"The {label} for {names[e.id]} must be between 0 and 100,000.")
        if e.limit is not None and e.minimum is not None and e.minimum > e.limit:
            raise ValueError(f"The minimum for {names[e.id]} is above its limit.")
    for r, x in s.demand:
        if r not in PADDS:
            raise LookupError(f"Unknown region: {r}. Choose from {', '.join(PADDS)}.")
        if not abs(x) <= (m.regions[r].lines["demand"]["value"] or 0.0):
            raise ValueError(f"The change in demand is larger than all the demand of {D.in_text(r)}.")
    known = {*PADDS, *(f"TR:{t}" for t in D.TRADE_REGIONS)}
    for id_, x in s.prices:
        if id_ not in known:
            raise LookupError(f"Unknown place: {id_}. Choose a region, or a part of the world from the list.")
        L.check_price(x, D.region_name(id_))
    if len({id_ for id_, _ in s.prices}) < len(s.prices):
        raise ValueError("Enter one price for each place.")
    if s.credits is not None and not 0 <= s.credits <= 100:
        raise ValueError("The cost of fuel credits must be between $0 and $100 a barrel.")
    for k in (*ABOVE, "unmet"):
        x = getattr(s, k)
        if x is not None and not 0 <= x <= 10_000:
            raise ValueError("Each cost of last resort must be between $0 and $10,000 a barrel.")


def build(m: Month, s: Settings = Settings()) -> Problem:
    """Turn the month and the user's settings into columns, rules and needs."""
    check_settings(m, s)
    m = priced(m, s)
    edits = {e.id: e for e in s.edits}
    costs, scale = lever_costs(m, s), 1 + s.limit_pct / 100
    columns = [_arc_column(a, m, s, edits.get(a.id), scale) for a in m.arcs]
    for f in m.flex:
        label, sign, kind = LEVERS[f.kind]
        columns.append(Column(f"{f.kind}:{f.region}", f"{label}: {D.region_name(f.region)}", costs[kind], 0.0, f.limit, ((f.region, sign),), flex=f))

    need = {r: sum(a.moved * ((a.destination == r) - (a.origin == r)) for a in m.arcs) for r in PADDS}
    added, groups = dict(s.demand), _groups(m, s, columns, edits, scale)
    for r in PADDS:
        need[r] += added.get(r, 0.0) + (m.regions[r].lines["demand"]["value"] or 0.0) * s.demand_pct / 100
    for g in groups:
        if g.kind == "imports":
            r = g.id.removeprefix("imports>")
            need[r] += held_imports(m, r) - g.held                  # a limit below what the model holds leaves no room for a part of it, so other barrels take its place
    return Problem(m, s, tuple(columns), tuple(groups), need, costs)


def held_imports(m: Month, r: str) -> float:
    """Imports into a region that have no public cost, in kb/d. The model leaves them as they were."""
    return sum(h.volume for h in m.held if h.id.startswith("TR:") and h.id.endswith(f">{r}"))


def _arc_column(a: Arc, m: Month, s: Settings, e: Edit | None, scale: float) -> Column:
    cost = arc_cost(a, m, s.case, s.ship_pct) if e is None or e.cost is None else e.cost + entry_cost(a, m, s.case)
    high, basis = a.limit * scale, a.limit_basis if scale == 1 else "what_if"
    if s.recent_imports and a.kind == "import":
        high, basis = a.recent, "what_if"
    if e is not None and e.limit is not None:
        high, basis = e.limit, "yours"
    low, why = a.floor, "only_way" if a.floor else ""
    if a.moved * s.committed_pct / 100 > low:
        low, why = a.moved * s.committed_pct / 100, "committed"
    if e is not None and e.minimum is not None:
        low, why = e.minimum, "yours" if e.minimum else ""
    if s.hold_imports and a.kind == "import":
        low = high = a.moved
    ends = ((a.destination, 1),) if a.kind == "import" else ((a.origin, -1), (a.destination, 1))
    return Column(a.id, arc_name(a.kind, a.origin, a.destination, a.mode), cost, min(low, high), high, ends, arc=a, limit_basis=basis, floor_basis=why)


def _groups(m: Month, s: Settings, columns: list[Column], edits: dict[str, Edit], scale: float) -> list[Group]:
    out = []
    for r in PADDS:
        js = tuple(j for j, c in enumerate(columns) if c.arc and c.arc.kind == "import" and c.arc.destination == r)
        if not js:
            continue
        e, held, top = edits.get(f"imports>{r}"), held_imports(m, r), m.regions[r].imports_high
        now, mine = sum(columns[j].arc.moved for j in js), e is not None and e.limit is not None
        limit = e.limit if mine else max(top, now + held) * scale
        kept = min(held, limit)                         # a user can set a limit below what the model holds
        room = max(limit - kept, now) if s.hold_imports else limit - kept                # imports fixed at what arrived must not break this rule
        note = ("Your limit. " if mine else "") + f"The highest month for all imports together in five years was {top:,.1f} kb/d."
        if kept >= TRACE:
            note += f" {kept:,.1f} kb/d under this limit has no public cost, so the model leaves it as it was."
        out.append(Group(f"imports>{r}", f"All imports to {D.in_text(r)}", "imports", js, room, note, kept))
    if s.keep_two_way:
        for i, a in enumerate(PADDS):
            for b in PADDS[i + 1:]:
                ways = {way: tuple(j for j, c in enumerate(columns) if c.arc and c.arc.kind == "domestic" and (c.arc.origin, c.arc.destination) == way) for way in ((a, b), (b, a))}
                moved = {way: sum(columns[j].arc.moved for j in js) for way, js in ways.items()}
                smaller = min(moved.values())
                if smaller < 0.5:
                    continue
                for (start, end), js in ways.items():
                    keep = min(smaller, sum(columns[j].high for j in js))
                    out.append(Group(f"both>{start}>{end}", f"{D.region_name(start)} to {D.in_text(end)}, all modes", "two_way", js, keep,
                                     f"In the month {smaller:,.1f} kb/d crossed this border in each direction. Those barrels serve different places, so the model keeps them."))
    return out


# ---------------------------------------------------------------------------
# Solve
# ---------------------------------------------------------------------------
#: Every solve runs on this one thread, and callers wait for their turn. HiGHS keeps helper threads for each thread that
#: calls it. When several threads called it, the whole server died within about 100 solves, and a lock did not help.
_SOLVER = host.one_thread("solver")


def _linprog(c: np.ndarray, **rules) -> tuple:
    """The solver's answer, and how many milliseconds it took. Call it only through ``_SOLVER``."""
    from scipy.optimize import linprog       # 324 modules. Only a solution needs them, so the server starts without them.

    start = time.perf_counter()
    r = linprog(c, method="highs", **rules)
    return r, (time.perf_counter() - start) * 1000


def solve(p: Problem, extra: dict[str, float] | None = None) -> Solution:
    """The cheapest pattern. ``extra`` adds kb/d to the need of a region without building the problem again."""
    a = p.arrays
    b_eq = a["b_eq"] + np.array([(extra or {}).get(r, 0.0) for r in PADDS])
    r, ms = _SOLVER.submit(_linprog, a["c"], A_ub=a["A_ub"], b_ub=a["b_ub"], A_eq=a["A_eq"], b_eq=b_eq, bounds=a["bounds"]).result()
    if not r.success:
        raise ValueError("The model found no way to meet these limits. Raise a limit or lower a minimum, then try again.")
    return Solution(r.x, float(r.fun), np.asarray(r.eqlin.marginals), -np.asarray(r.upper.marginals), np.asarray(r.lower.marginals),
                    -np.asarray(r.ineqlin.marginals) if a["A_ub"] is not None else np.zeros(0), ms)


def trips_are_enough(p: Problem) -> bool:
    """Could trips alone meet every rule, whatever they cost? Then a change in stocks, exports or output is a choice and not a need."""
    a = p.arrays
    trips_only = np.array([(lo, hi if c.arc else 0.0) for c, (lo, hi) in zip(p.columns, a["bounds"])])
    return bool(_SOLVER.submit(_linprog, a["c"], A_ub=a["A_ub"], b_ub=a["b_ub"], A_eq=a["A_eq"], b_eq=a["b_eq"], bounds=trips_only).result()[0].success)


@cache
def _load_solver() -> None:
    """Solve a tiny problem, so that HiGHS is in memory. Its first use in a process can take a second on a busy laptop."""
    for presolve in (True, False):
        _linprog([1.0, 2.0], A_ub=[[1.0, 0.0]], b_ub=[1.0], A_eq=[[1.0, 1.0]], b_eq=[2.0], bounds=[(0.0, 5.0)] * 2, options={"presolve": presolve})


def prepare_solver() -> None:
    """Load the solver in the background, so that the first question about the network does not wait for it."""
    host.ahead(lambda: _SOLVER.submit(_load_solver))


def actual_flows(p: Problem) -> np.ndarray:
    """The month as it happened, in the same columns as a solution."""
    return np.array([c.arc.moved if c.arc else 0.0 for c in p.columns])


def cost_parts(p: Problem, x: np.ndarray) -> dict[str, float]:
    """Total cost by kind, added up flow by flow. Thousand dollars a day."""
    out = {"domestic": 0.0, "imports": 0.0, "changes": 0.0, "unmet": 0.0}
    for c, v in zip(p.columns, x):
        kind = ("imports" if c.arc.kind == "import" else "domestic") if c.arc else ("unmet" if LEVERS[c.flex.kind][2] == "unmet" else "changes")
        out[kind] += c.cost * float(v)
    return out


# ---------------------------------------------------------------------------
# Check the answer without the solver
# ---------------------------------------------------------------------------
def breaches(p: Problem, x: np.ndarray, extra: dict[str, float] | None = None) -> dict[str, float]:
    """The largest amount by which a set of flows breaks each kind of rule, in kb/d. Worked out from the flows alone, one region at a time."""
    balance = 0.0
    for r in PADDS:
        arrives = sum(float(v) for c, v in zip(p.columns, x) for place, sign in c.ends if place == r and sign > 0)
        leaves = sum(float(v) for c, v in zip(p.columns, x) for place, sign in c.ends if place == r and sign < 0)
        balance = max(balance, abs(arrives - leaves - p.need[r] - (extra or {}).get(r, 0.0)))
    over = max((float(v) - c.high for c, v in zip(p.columns, x)), default=0.0)
    under = max((c.low - float(v) for c, v in zip(p.columns, x)), default=0.0)
    rules = max((g.sign * (sum(float(x[j]) for j in g.members) - g.limit) for g in p.groups), default=0.0)
    return {"balance": balance, "limit": max(0.0, over), "minimum": max(0.0, under), "rules": max(0.0, rules)}


def dual_value(p: Problem, s: Solution) -> float:
    """The same total cost, worked out from the shadow prices instead of the flows. If ``dual_breach`` is zero too, no pattern can cost less."""
    value = sum(float(y) * p.need[r] for y, r in zip(s.shadow, PADDS))
    value += sum(float(lo) * c.low - float(up) * c.high for c, lo, up in zip(p.columns, s.at_floor, s.at_limit) if abs(lo) > EPS or abs(up) > EPS)
    return value - sum(float(y) * g.sign * g.limit for y, g in zip(s.group, p.groups))


def dual_breach(p: Problem, s: Solution) -> float:
    """The largest amount in $/bbl by which the shadow prices fail to explain the cost of a flow, or by which a limit is worth less than nothing.

    A flow must cost what the barrel gains on the way, plus what its minimum adds, less what its limit and the rules hold back.
    """
    worst = max(0.0, *(-float(y) for y in (*s.at_floor, *s.at_limit, *s.group)))
    for j, c in enumerate(p.columns):
        gain = sum(sign * float(s.shadow[PADDS.index(r)]) for r, sign in c.ends)
        rules = sum(g.sign * float(y) for g, y in zip(p.groups, s.group) if j in g.members)
        worst = max(worst, abs(c.cost - gain + rules - float(s.at_floor[j]) + float(s.at_limit[j])))
    return worst


@dataclass(frozen=True)
class Shadow:
    """What one barrel more or less is worth in a region."""

    region: str
    dual: float                         # from the solver
    more: float                         # rise in cost with 1 kb/d more demand
    less: float                         # fall in cost with 1 kb/d less demand, which is what an extra barrel saves
    moves: tuple[tuple[int, float], ...]                # what changes when one more barrel is there: column and change per barrel

    @property
    def confirmed(self) -> bool:
        """The solver's price lies between the two measured ones. They differ where a limit is reached at exactly this point."""
        return min(self.less, self.more) - 1e-4 <= self.dual <= max(self.less, self.more) + 1e-4


def shadows(p: Problem, s: Solution) -> list[Shadow]:
    """Each region's shadow price, checked by changing its demand by 1 kb/d and solving again."""
    out = []
    for i, r in enumerate(PADDS):
        up, down = solve(p, {r: STEP}), solve(p, {r: -STEP})
        moves = tuple((j, float(d) / STEP) for j, d in enumerate(down.x - s.x) if abs(d) > 1e-4)
        out.append(Shadow(r, float(s.shadow[i]), (up.cost - s.cost) / STEP, (s.cost - down.cost) / STEP, moves))
    return out


# ---------------------------------------------------------------------------
# What explains the gap, and what changes the answer
# ---------------------------------------------------------------------------
def explain_gap(p: Problem, s: Solution) -> dict[str, float]:
    """Split the saving against the actual month, in thousand dollars a day.

    First the model may change only the routes between regions, then the imports too. ``both_ways`` is
    what it would save on top if it could also cancel barrels that cross the same border in both directions.
    """
    actual = cost_parts(p, actual_flows(p))
    whole = sum(actual.values()) - s.cost
    routes = sum(actual.values()) - solve(build(p.month, replace(p.settings, hold_imports=True))).cost
    out = {"total": whole, "routes": routes, "imports": whole - routes}
    if p.settings.keep_two_way:
        out["both_ways"] = s.cost - solve(build(p.month, replace(p.settings, keep_two_way=False))).cost
    return out


@dataclass(frozen=True)
class Case:
    """One line of the what-if table."""

    id: str
    label: str
    problem: Problem
    solution: Solution | None           # None when no pattern meets the limits of this case
    actual_cost: float | None           # the actual flows at this case's costs. None when demand differs, because the volumes do not match


WHAT_IF = (
    ("demand_down", "Demand 5% lower in every region", {"demand_pct": -5.0}),
    ("demand_up", "Demand 5% higher in every region", {"demand_pct": 5.0}),
    ("limits_down", "Every limit 10% lower", {"limit_pct": -10.0}),
    ("limits_up", "Every limit 10% higher", {"limit_pct": 10.0}),
    ("recent", "No import above its 12-month high", {"recent_imports": True}),
    ("ships_up", "Ship and barge freight 25% higher", {"ship_pct": 25.0}),
    ("overseas_down", "Barrels from overseas $5 cheaper at the origin", {"overseas": -5.0}),
    ("credits_up", "Fuel credits on imports 50% dearer", {"credits_pct": 50.0}),
    ("low", "Every cost at the low end of its range", {"case": "low"}),
    ("high", "Every cost at the high end of its range", {"case": "high"}),
    ("committed", "Half of every movement fixed by contract", {"committed_pct": 50.0}),
)


def what_if(p: Problem) -> list[Case]:
    """Solve again with demand, limits, freight and prices moved one at a time."""
    out = []
    for id_, label, change in WHAT_IF:
        if "credits_pct" in change and p.month.product not in CREDITED:
            continue
        q = build(p.month, replace(p.settings, **change))
        fair = "demand_pct" not in change and not p.settings.demand
        try:
            answer = solve(q)
        except ValueError:
            answer = None                               # one impossible case must not hide the others
        out.append(Case(id_, label, q, answer, sum(cost_parts(q, actual_flows(q)).values()) if fair else None))
    return out
