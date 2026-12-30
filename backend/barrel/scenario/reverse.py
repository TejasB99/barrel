"""Reverse stress tests: choose an outcome, and BARREL works back to the change that causes it.

A scenario asks what a shock does to stocks. A reverse test asks how large a change must be before
stocks reach a level you choose. There are five questions:

* ``loss``: how much supply can a region lose?
* ``demand``: how much extra demand can it absorb?
* ``supply``: how much extra supply does it need, for example to hold 20 days of supply?
* ``imports``: what import rate does it need?
* ``production``: how much more does it have to produce?

**One equation answers all five.** A steady change of x kb/d moves stocks by x thousand barrels on
every day that it lasts. So on any day

    x = (distance between stocks and target, in thousand barrels) / (days since the change began)

For a loss, the smallest x over the period decides. For extra supply, the largest x decides, because
the target has to hold on every day that counts.

**The engine checks the answer.** BARREL turns it into an ordinary scenario and runs it. Stocks must
touch the target, or the response says so. Where a limit in the engine breaks the equation, for
example a loss larger than all supply, the engine searches for the answer itself.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any, Literal

import numpy as np
import pandas as pd
from pydantic import Field

from ..analytics import balances as B
from ..core.taxonomy import PADDS, DataClass
from ..store.repo import Repo
from . import engine as N
from . import results as O
from .baseline import MAX_DAYS, Baseline, get_baseline
from .evidence import plain_date
from .responses import room
from .shocks import (FUEL, MAX_SHOCKS, PLACE, Book, Cases, Context, DemandChange, MarketProduct, MarketResponse, P, Padd, R, Scenario, ScenarioFocus, ScenarioOverride, Spec, SupplyChange, Sweep, area_name,
                     check_numbers, default_start, number, resolve, show)

QuestionId = Literal["loss", "supply", "demand", "imports", "production"]
TargetId = Literal["five_year_low", "five_year_average", "record_low", "level", "cover", "start"]

DRAWS = 500
AFTER = 30                      # days shown after the change ends
SETTLE = 7                      # extra supply gets a week before the target counts
CATCH_UP = 30                   # or a month, if stocks are below the target when it starts
TOLERANCE = 0.005               # MMbbl. The equation and the engine must agree to within five thousand barrels
NOTHING = 0.05                  # kb/d
LARGEST = 10_000.0              # kb/d
USUAL_COVER = 20.0              # days
SHOCK = "reverse"               # id of the change inside the forward scenario


@dataclass(frozen=True)
class Kind:
    name: str                   # in the list of questions
    about: str
    ask: str                    # with the place, the product and the target filled in
    noun: str                   # what the answer measures
    target: TargetId            # the usual target
    days: int                   # the usual length
    adds: bool                  # the change adds barrels


QUESTIONS: dict[str, Kind] = {
    "loss": Kind("Loss of supply", "How much supply can the region lose before stocks reach the target?",
                 "How much {fuel} supply can {place} lose before stocks reach {target}?", "Loss of supply", "five_year_low", 30, False),
    "supply": Kind("Extra supply", "How much extra supply keeps stocks at or above the target?",
                   "How much extra {fuel} supply does {place} need to keep stocks at or above {target}?", "Extra supply", "cover", 60, True),
    "demand": Kind("Extra demand", "How much extra demand can the region absorb before stocks reach the target?",
                   "How much extra {fuel} demand can {place} absorb before stocks reach {target}?", "Extra demand", "five_year_low", 30, False),
    "imports": Kind("Import rate", "What import rate brings stocks to the target by the last day?",
                    "What rate of {fuel} imports does {place} need for stocks to end at {target}?", "Import rate", "start", 60, True),
    "production": Kind("Extra production", "How much more must the region produce to bring stocks to the target by the last day?",
                       "How much more {fuel} must {place} produce for stocks to end at {target}?", "Extra production", "five_year_average", 60, True),
}


@dataclass(frozen=True)
class Goal:
    name: str                   # in the list of targets
    words: str                  # inside a sentence
    about: str


TARGETS: dict[str, Goal] = {
    "five_year_low": Goal("Five-year low", "the five-year low", "The lowest level for the same week in the last five years."),
    "five_year_average": Goal("Five-year average", "the five-year average", "The average level for the same week in the last five years."),
    "record_low": Goal("Lowest on record", "the lowest level on record", "The lowest weekly level since 2010."),
    "level": Goal("A level of your own", "{value} MMbbl", "Any level in MMbbl that you choose."),
    "cover": Goal("Days of supply", "{value} days of supply", "Stocks divided by average daily demand, as in the balance. For crude, demand is refinery runs."),
    "start": Goal("Starting level", "their starting level", "Stocks on the day before the change begins."),
}
VALUES = {"level": (0.1, 1_000.0, "MMbbl"), "cover": (0.5, 365.0, "days")}      # targets that need a number
LINE = {"loss": "all", "supply": "all", "imports": "imports", "production": "production"}


class ReverseQuestion(Spec):
    """One reverse stress test. Leave anything out to get BARREL's usual choice."""

    question: QuestionId = Field("loss", title="Question")
    region: Padd = Field("P1", title="Region")
    product: MarketProduct = Field("DISTILLATE", title="Product")
    target: TargetId | None = Field(None, title="Target", description="Leave out for the usual target of the question. If stocks are already below the five-year low, that is the lowest level on record.")
    value: float | None = Field(None, title="Level or days of supply", description="Needed for a level of your own. Days of supply are 20 unless you change them.")
    start: date | None = Field(None, title="Start", description="First day of the change. Leave out for two weeks after the latest stocks.")
    days: int | None = number(None, "Length", "days", 1, 180, "How long the change lasts. The target counts within this time.")
    hold_from: date | None = Field(None, title="Target counts from", description="For extra supply, imports and production: the first day on which stocks must be at the target.")
    limit_kbd: float | None = number(None, "Largest change you allow", "kb/d", 0.1, LARGEST, "BARREL says where stocks would be at this limit.")
    scenario: Scenario | None = Field(None, title="Starting point", description="Start from this scenario instead of the baseline. BARREL uses its path with no response.")
    overrides: list[ScenarioOverride] = Field(default_factory=list, title="Changed assumptions")


# ---------------------------------------------------------------------------
# Setting up
# ---------------------------------------------------------------------------
@dataclass
class Setting:
    """One question with every blank filled in. Days count from the latest stocks, which are day 0."""

    repo: Repo
    q: ReverseQuestion
    kind: Kind
    target: TargetId
    base: Baseline
    ctx: Context                                    # its baseline starts on the day before the change
    first: int                                      # first and last day of the change
    last: int
    late: int                                       # days by which the extra barrels start later than planned
    hold: int | None                                # first day on which the target counts. None means the last day only
    hold_note: str
    start: Scenario | None                          # the starting scenario, with dates
    run: N.Run | None                               # and its run with no response
    target_note: str = ""                           # why BARREL chose another target than the usual one
    target_why: str = ""                            # the same in a few words
    flows: dict[str, np.ndarray] = field(default_factory=dict)      # own, imports, receipts, demand and stock by day, at the starting point

    @property
    def cell(self) -> tuple[int, int]:
        return R[self.q.region], P[self.q.product]

    @property
    def name(self) -> str:
        return f"{area_name(self.q.region)} {FUEL[self.q.product]}"

    @property
    def goal(self) -> str:
        """The target in words."""
        words = TARGETS[self.target].words
        return words.format(value=show(self.value("reverse.target"))) if self.target in VALUES else words

    def value(self, id: str) -> float:
        return self.ctx.book.items[id].central

    def day(self, t: int, year: bool = False) -> str:
        return plain_date(self.base.dates[t], year=year or self.base.dates[t].year != self.base.dates[self.first].year)

    def average(self, flow: str) -> float:
        """Average rate of a starting flow while the change lasts, in kb/d."""
        return float(self.flows[flow][self.first : self.last + 1].mean())

    @property
    def counts(self) -> np.ndarray:
        """The days on which the target counts."""
        begin = self.first if not self.kind.adds else self.last if self.hold is None else min(self.hold, self.last)
        return np.arange(begin, self.last + 1)


def prepare(repo: Repo, q: ReverseQuestion) -> Setting:
    """Check the inputs, fill in the blanks and record every assumption."""
    base, kind, target = get_baseline(repo), QUESTIONS[q.question], q.target or QUESTIONS[q.question].target
    check_numbers(q, "Reverse test")
    if q.product == "CRUDE" and q.question == "demand":
        raise ValueError("Demand for crude is refinery runs. Choose a product, or ask how much crude supply the region can lose.")
    book, noun, region = Book(q.overrides), kind.noun.lower(), q.region
    add = book.add
    add("reverse.days", f"{kind.noun}: days it lasts", "days", q.days or kind.days, 0.8 * (q.days or kind.days), 1.2 * (q.days or kind.days), cls=DataClass.SCENARIO, group="shock", in_band=False,
        bounds=(1, 180), basis=f"{'You set this.' if q.days else 'This is the usual length for this question.'} The range of 20% either way only shows how much the answer depends on it.")
    length = int(round(book.items["reverse.days"].central))
    start = q.start or default_start(base)
    if start < base.dates[1].date():
        raise ValueError(f"The change starts on {plain_date(start)}, but stocks are already known to {plain_date(base.origin)}. Choose a start from {plain_date(base.dates[1])}.")
    if start > base.dates[MAX_DAYS - length + 1].date():
        raise ValueError(f"The change would end after {plain_date(base.dates[MAX_DAYS])}, the last day that BARREL can project. Choose an earlier start or a shorter length.")
    first = base.dates.get_loc(pd.Timestamp(start))
    last = first + length - 1
    late = 0
    if kind.adds:
        add("reverse.late", f"{kind.noun}: days it starts late", "days", 0.0, 0.0, float(min(7, length // 2)), cls=DataClass.SCENARIO, group="shock", in_band=False, bounds=(0, max(length - 1, 0)),
            basis="BARREL tests what happens if the first extra barrel comes up to a week later than planned.")
        late = int(round(book.items["reverse.late"].central))
    ctx = Context(repo, base.skip(first - 1), book, length, (base.dates[first], base.dates[last]), {})

    s = Setting(repo, q, kind, target, base, ctx, first, last, late, None, "", None, None)
    _starting_point(s, last + max(AFTER, int(np.ceil(0.2 * length)) + 1))
    _assumptions(s, noun, region)
    _hold(s)
    _check_target(s)
    return s


def _starting_point(s: Setting, days: int) -> None:
    """Stocks and flows before the change: the baseline, or a scenario of the user's with no response."""
    base, (r, p), q = s.base, s.cell, s.q
    days = min(max(days, 28), MAX_DAYS)
    line = lambda name: base.flow(name, days)[:, r, p].copy()
    own, bought, used = line("field_production" if q.product == "CRUDE" else "refinery_production"), line("imports"), line("refinery_inputs" if q.product == "CRUDE" else "product_supplied")
    received = base.corridor(days)[:, :, r, p].sum(axis=1)
    stock = base.stocks[: days + 1, r, p].copy()
    shown = stock.copy()
    if q.scenario:
        wanted = resolve(q.scenario.model_copy(update={"responses": [], "horizon_days": MAX_DAYS}), base)
        if len(wanted.shocks) >= MAX_SHOCKS:
            raise ValueError(f"A reverse test adds one shock, and a scenario can hold up to {MAX_SHOCKS}. Remove one from the starting scenario.")
        if any(x.id == SHOCK for x in wanted.shocks):
            raise ValueError(f"The starting scenario has a shock with the id {SHOCK!r}, which BARREL needs for the answer. Rename it.")
        later = [base.dates.get_loc(pd.Timestamp(x.start)) for x in wanted.shocks]
        days = min(max([days, *(t + 1 for t in later)]), MAX_DAYS)
        s.start = wanted.model_copy(update={"horizon_days": days})
        s.run = N.run(s.repo, s.start, bands=False)
        return _from_run(s, days)
    s.flows = {"own": own, "imports": bought, "receipts": received, "demand": used}
    s.flows = {k: np.r_[v[0], v] for k, v in s.flows.items()} | {"stock": stock, "shown": shown}          # one value for each day from day 0


def _from_run(s: Setting, days: int) -> None:
    """The starting flows and stocks of a scenario. Demand that went unmet counts as missing stock, so that extra supply has to cover it first."""
    base, (r, p), run = s.base, s.cell, s.run
    changes = N.line_changes(run.main, run.days)

    def line(name: str) -> np.ndarray:
        out = base.flow(name, days)[:, r, p].copy()
        if name in changes:
            out[run.offset :] += changes[name][:, r, p, 0]
        return out

    crude = s.q.product == "CRUDE"
    received = base.corridor(days)[:, :, r, p].sum(axis=1)
    for (_, d, product), change in run.main.ledger.corridors.items():
        if (d, product) == (r, p):
            received[run.offset :] += change[:, 0]
    s.flows = {"own": line("field_production" if crude else "refinery_production"), "imports": line("imports"), "receipts": received, "demand": line("refinery_inputs" if crude else "product_supplied")}
    s.flows = {k: np.r_[v[0], v] for k, v in s.flows.items()}
    level, i = base.stocks[: days + 1, r, p].copy(), run.cell(r, p)
    if i is not None:
        level[run.offset :] += run.main.gap[:, i, 0]
    s.flows["shown"], missed = level.copy(), np.zeros(days + 1)
    if i is not None:
        missed[run.offset + 1 :] = np.cumsum(run.main.unmet[:, i, 0]) / 1000.0
    s.flows["stock"] = level - missed


def _assumptions(s: Setting, noun: str, region: str) -> None:
    q, book, base, (r, p) = s.q, s.ctx.book, s.base, s.cell
    N.add_baseline_error(book)
    past = base.past_errors(s.last)
    ends = [0.0, 0.0]
    if len(past):
        ends = sorted(float(x) for x in np.percentile(-base.by_day(past[:, :, r, p].T, s.last)[s.last], O.BAND))
    book.add("reverse.stocks", "Stocks above or below the starting path", "MMbbl", 0.0, min(ends[0], 0.0), max(ends[1], 0.0), cls=DataClass.ESTIMATED, group="baseline", in_band=False, bounds=(-float("inf"), float("inf")),
             basis="0 keeps BARREL's path. The range is how far eight in ten past baselines were from the outcome on the last day. The 80% range of the answer uses those past errors in full.")
    _usual_target(s)
    if s.target in VALUES:
        low, high, unit = VALUES[s.target]
        value = q.value if q.value is not None else USUAL_COVER if s.target == "cover" else None
        if value is None:
            raise ValueError("Give the level in MMbbl that stocks should reach.")
        if not np.isfinite(value) or not low <= value <= high:
            raise ValueError(f"Reverse test: the {'level' if s.target == 'level' else 'target'} must be between {show(low)} and {show(high)} {unit}. You entered {show(value) if np.isfinite(value) else value}.")
        book.add("reverse.target", "Target level" if s.target == "level" else "Target days of supply", unit, value, 0.95 * value, 1.05 * value, cls=DataClass.SCENARIO, group="stocks", in_band=False, bounds=(low, high),
                 basis=f"{'You set this.' if q.value is not None else 'This is the usual value for this question.'} The range of 5% either way only shows how much the answer depends on it.")
    else:
        book.add("reverse.target", f"Target, as a share of {TARGETS[s.target].words}", "%", 100.0, 95.0, 105.0, cls=DataClass.SCENARIO, group="stocks", in_band=False, bounds=(1, 1000),
                 basis=f"{TARGETS[s.target].about} The range of 5% either way only shows how much the answer depends on the target.")
    if s.target == "cover":
        average = s.average("demand")
        if not average > NOTHING:
            raise ValueError(f"EIA reports no {FUEL[q.product]} demand for {PLACE[region]}, so days of supply do not exist there. Choose another target.")
        row = "refinery_inputs" if q.product == "CRUDE" else "product_supplied"
        past_demand = B.get_balance(s.repo, q.product, region, "M").values[row].dropna()
        months = set(base.dates[s.first : s.last + 1].month)
        years = past_demand[past_demand.index.month.isin(months)].pipe(lambda x: x.groupby(x.index.year).mean()).tail(5)
        what = "refinery runs" if q.product == "CRUDE" else "demand"
        book.add("reverse.demand", f"{s.name} {what} for days of supply", "kb/d", average, float(years.min()), float(years.max()), cls=DataClass.ESTIMATED, group="demand",
                 basis=f"The baseline average while the change lasts. The range is the lowest and highest average of the same calendar months in {years.index[0]} to {years.index[-1]}.")
    if q.question == "demand" and q.product == "GASOLINE":
        s.ctx.ethanol(region)
    if q.question == "production" and q.product != "CRUDE":
        s.ctx.yields(region)


def _usual_target(s: Setting) -> None:
    """If stocks are already at or below the five-year low, no loss is needed to reach it. A question without a target then asks about the lowest level on record."""
    if s.q.target or s.target != "five_year_low":
        return
    t = s.counts
    spare = s.flows["stock"][t] + s.value("reverse.stocks") - s.base.normal["min"][t, *s.cell]
    if not np.isfinite(spare).all() or (1000 * spare / (t - s.first + 1)).min() > NOTHING:
        return
    below, when = -float(spare.min()), s.day(int(t[spare.argmin()]))
    s.target = "record_low"
    path, where = "starting scenario" if s.start else "baseline", f"{'at' if below < 0.05 else f'{O.volume(below)} below'} the five-year low on {when}"
    s.target_note = f"In the {path}, stocks are already {where}. So the target here is the lowest level on record."
    s.target_why = f"the lowest on record. The {path} itself is {where}"


def _hold(s: Setting) -> None:
    """Decide from which day the target counts, and say why."""
    if not s.kind.adds:
        s.hold_note = f"The target counts on every day from {s.day(s.first)} to {s.day(s.last)}."
        if s.q.hold_from:
            s.ctx.warn("The day from which the target counts applies to extra supply, imports and production. This question tests every day of the change.")
        return
    if s.q.hold_from:
        t = (pd.Timestamp(s.q.hold_from) - s.base.origin).days
        if not s.first <= t <= s.last:
            raise ValueError(f"The target must count from a day between {plain_date(s.base.dates[s.first])} and {plain_date(s.base.dates[s.last])}, while the change lasts. You entered {plain_date(s.q.hold_from)}.")
        s.hold, s.hold_note = t, f"The target counts from {s.day(t)}, the day you chose."
        return
    if s.q.question != "supply":
        s.hold_note = f"The target counts on {s.day(s.last)}, the last day."
        return
    before = s.first - 1
    ready = s.flows["stock"][before] >= _reference(s)[before]
    s.hold = min(s.first + (SETTLE if ready else CATCH_UP) - 1, s.last)
    s.hold_note = (f"The target counts from {s.day(s.hold)}, a week after the extra supply starts." if ready else
                   f"Stocks are below the target when the extra supply starts, so BARREL gives them until {s.day(s.hold)} to catch up. You can choose another day.")


def _reference(s: Setting) -> np.ndarray:
    """The target in MMbbl for every day, in the central case."""
    size, days, (r, p) = s.value("reverse.target"), len(s.flows["stock"]), s.cell
    if s.target == "level":
        return np.full(days, size)
    if s.target == "cover":
        return size * s.flows["demand"] * s.value("reverse.demand") / s.average("demand") / 1000.0
    level = {"five_year_low": lambda: s.base.normal["min"][:days, r, p], "five_year_average": lambda: s.base.normal["avg"][:days, r, p], "record_low": lambda: np.full(days, s.base.floor[r, p]),
             "start": lambda: np.full(days, s.flows["stock"][s.first - 1] + s.value("reverse.stocks"))}[s.target]()
    return level * size / 100.0


def _check_target(s: Setting) -> None:
    target = _reference(s)[s.counts]
    if not np.isfinite(target).all():
        raise ValueError("The five-year range needs at least three earlier years for every week. Choose a level or days of supply instead.")
    floor = float(s.base.floor[s.cell])
    if not s.kind.adds and target.min() < floor - 0.01:
        what = f"{s.goal} is {target.min():.1f} MMbbl" if s.target != "level" else f"{target.min():.1f} MMbbl is your target"
        raise ValueError(f"{what[0].upper()}{what[1:]}, but {s.name} stocks have not been below {floor:.1f} MMbbl since {s.base.floor_since}. BARREL does not take stocks below that level, because the least that tanks need is not public. Choose a higher target.")


# ---------------------------------------------------------------------------
# The equation
# ---------------------------------------------------------------------------
@dataclass
class Worked:
    """The equation, solved for every case."""

    size: np.ndarray                # kb/d [case]. Negative means that the starting path is already past the target
    when: int                       # the day that decides the central case
    stock: float                    # MMbbl on that day, before the change
    target: float
    force: float                    # days since the change began
    curve: np.ndarray               # central answer for every length, from one day upwards


def work(s: Setting, cases: Cases) -> Worked:
    """Solve for the size of the change in every case at once."""
    c, adds, first = cases.values, s.kind.adds, s.first - 1
    day = np.arange(len(s.flows["stock"]))[:, None]
    final = first + c["reverse.days"]                               # the last day, which can be a part day in the low and high cases
    last = np.minimum(np.ceil(final), len(day) - 1)
    force = np.clip(np.minimum(day, final) - first - c.get("reverse.late", 0.0), 0.0, None)
    stock = s.flows["stock"][:, None] + c["reverse.stocks"]
    drawn = N.path_errors(s.base, cases, len(day) - 1, [s.cell], floor=False)           # stocks below the floor stand for barrels that are missing, as in _from_run
    if drawn is not None:
        stock[:, cases.first_draw :] -= drawn[:, 0]
    target = _targets(s, stock, c)
    blend = c[f"ethanol.{s.q.region}"] / 100.0 if f"ethanol.{s.q.region}" in c else 0.0
    each = force * (1.0 - blend) + (c["reverse.target"] if s.target == "cover" and s.q.question == "demand" else 0.0)      # thousand barrels moved by each kb/d
    size = np.divide((stock - target) * (-1000.0 if adds else 1000.0), each, out=np.full(stock.shape, np.nan), where=force > 0)

    begin = s.first if not adds else last if s.hold is None else np.minimum(s.hold, last)
    blank = -np.inf if adds else np.inf
    inside = np.where((day >= begin) & (day <= last) & (force > 0), size, blank)
    when = inside.argmax(axis=0) if adds else inside.argmin(axis=0)
    at = int(when[0])
    return Worked(np.take_along_axis(inside, when[None], axis=0)[0], at, float(stock[at, 0]), float(target[at, 0]), float(force[at, 0]), _curve(s, cases))


def _targets(s: Setting, stock: np.ndarray, c: dict[str, np.ndarray]) -> np.ndarray:
    size = c["reverse.target"]
    if s.target == "level":
        return np.broadcast_to(size, stock.shape)
    if s.target == "start":
        return np.broadcast_to(stock[s.first - 1] * size / 100.0, stock.shape)
    central = _reference(s)[:, None] / s.value("reverse.target")
    return central * size * (c["reverse.demand"] / s.value("reverse.demand") if s.target == "cover" else 1.0)


def _curve(s: Setting, cases: Cases) -> np.ndarray:
    """The central answer if the change lasted 1, 2, 3 ... days. A target that counts on every day keeps its first day."""
    path, reach = _long_path(s), min(180, MAX_DAYS - s.first + 1)
    n = np.arange(1, reach + 1) - s.late
    t = np.arange(s.first, s.first + reach)
    each = np.where(n > 0, n, np.nan) * (1.0 - _blend(s)) + (s.value("reverse.target") if s.target == "cover" and s.q.question == "demand" else 0.0)
    size = (path["stock"][t] - path["target"][t]) * (-1000.0 if s.kind.adds else 1000.0) / each
    if not s.kind.adds:
        return np.maximum(np.fmin.accumulate(size), 0.0)
    if s.hold is None:
        return np.maximum(size, -s.average("imports") if s.q.question == "imports" else 0.0)
    return np.maximum(np.fmax.accumulate(np.where(t >= s.hold, size, np.nan)), 0.0)


def _blend(s: Setting) -> float:
    return s.value(f"ethanol.{s.q.region}") / 100.0 if f"ethanol.{s.q.region}" in s.ctx.book.items else 0.0


def _long_path(s: Setting) -> dict[str, np.ndarray]:
    """Starting stocks and target out to the last day that BARREL can project."""
    if len(s.flows["stock"]) == MAX_DAYS + 1:
        return {"stock": s.flows["stock"] + s.value("reverse.stocks"), "target": _reference(s)}
    full = Setting(s.repo, s.q, s.kind, s.target, s.base, s.ctx, s.first, s.last, s.late, s.hold, "", None, None)
    if s.start:
        full.start = s.start.model_copy(update={"horizon_days": MAX_DAYS})
        full.run = N.run(s.repo, full.start, bands=False)
        _from_run(full, MAX_DAYS)
    else:
        full.q = s.q.model_copy(update={"scenario": None})
        _starting_point(full, MAX_DAYS)
    return {"stock": full.flows["stock"] + s.value("reverse.stocks"), "target": _reference(full)}


# ---------------------------------------------------------------------------
# The same question, put to the engine
# ---------------------------------------------------------------------------
def kbd(x: float) -> str:
    """A rate as the screen prints it: no decimals from 100 kb/d up, and one below. So the headline, the answer and the equation show one number."""
    return f"{x:,.{0 if abs(x) >= 99.95 else 1}f} kb/d"


def forward(s: Setting, size: float, responses: list[MarketResponse] | None) -> Scenario:
    """The answer as an ordinary scenario."""
    q, begin = s.q, s.first + s.late
    common = dict(id=SHOCK, region=q.region, product=q.product, unit="kb/d", start=s.base.dates[begin].date(), days=s.last - begin + 1)
    shock = DemandChange(size=size, **common) if q.question == "demand" else SupplyChange(size=size if s.kind.adds else -size, line=LINE[q.question], **common)
    horizon = int(np.clip(s.last + AFTER, 28, MAX_DAYS))
    before = s.start.shocks if s.start else []
    horizon = min(max([horizon, *(s.base.dates.get_loc(pd.Timestamp(x.start)) + 1 for x in before)]), MAX_DAYS)
    changed = {o.id: o for o in [*(q.scenario.overrides if q.scenario else []), *q.overrides] if not o.id.startswith("reverse.")}
    return Scenario(name=f"{s.name}: {s.kind.noun.lower()} of {kbd(size)}", horizon_days=horizon, shocks=[*before, shock], responses=responses, overrides=list(changed.values()),
                    focus=ScenarioFocus(region=q.region, product=q.product))


def distance(s: Setting, run: N.Run, sizes: np.ndarray) -> np.ndarray:
    """How close stocks come to the target from above, for many sizes of the change at once. In MMbbl, negative if they pass it."""
    signed = sizes if s.kind.adds or s.q.question == "demand" else -sizes
    cases = Sweep(run.ctx.book, f"shock.{SHOCK}.size", signed)
    sim = N.simulate(run.ctx, run.makers, run.levers, cases, detail=False)
    gap, t = sim.gap[:, sim.ledger.cells[s.cell], Sweep.FIRST :], s.counts
    level = s.base.stocks[t, *s.cell][:, None] + s.value("reverse.stocks") + gap[t - run.offset]
    return (level - _reference(s)[t][:, None] - _own_cover(s, sizes)).min(axis=0)


def _own_cover(s: Setting, size: Any) -> Any:
    """Extra demand raises the stock that each day of cover needs."""
    return s.value("reverse.target") * size / 1000.0 if s.target == "cover" and s.q.question == "demand" else 0.0


def search(s: Setting, run: N.Run, low: float, high: float) -> float | None:
    """The smallest size at which the engine reaches the target, or None. Three passes, each forty times finer."""
    for _ in range(3):
        sizes = np.linspace(low, high, 41)
        gap = distance(s, run, sizes)
        there = np.flatnonzero(gap >= -1e-9 if s.kind.adds else gap <= 1e-9)
        if not len(there):
            return None
        k = int(there[0])
        if k == 0:
            return float(low)
        low, high, a, b = float(sizes[k - 1]), float(sizes[k]), float(gap[k - 1]), float(gap[k])
    return low + (high - low) * (a / (a - b) if a != b else 1.0)


# ---------------------------------------------------------------------------
# The whole answer
# ---------------------------------------------------------------------------
def solve(repo: Repo, q: ReverseQuestion) -> dict:
    """Answer one question, check it with the engine, and explain it."""
    s = prepare(repo, q)
    cases = Cases(s.ctx.book, DRAWS)
    w = work(s, cases)
    size, status, method = float(w.size[0]), "solved", "equation"
    plain = check = helped = None
    if size <= NOTHING:
        size, status = 0.0, "already"
    else:
        plain = N.run(repo, forward(s, min(size, LARGEST), []), bands=False)
        if size > LARGEST or not abs(distance(s, plain, np.array([size]))[0]) <= TOLERANCE:
            found = search(s, plain, min(size, LARGEST) * (0.0 if s.kind.adds else 1.0), LARGEST)
            method = "search"
            if found is None:
                status, plain = "out_of_reach", N.run(repo, forward(s, LARGEST, []), bands=False)
            else:
                size, plain = found, N.run(repo, forward(s, found, []), bands=False)
        check = _check(s, plain, size if status == "solved" else LARGEST)
        if status == "solved" and not s.kind.adds:
            helped = _with_responses(s, size)
    return _answer(s, cases, w, size, status, method, plain, check, helped)


def _check(s: Setting, run: N.Run, size: float) -> dict:
    """Run the answer forwards and compare stocks with the target."""
    path, t = O._over_horizon(run, run.main.gap[:, run.cell(*s.cell), 0]), s.counts
    level = s.base.stocks[: len(path), *s.cell] + path + s.value("reverse.stocks")
    target = _reference(s)[: len(path)] + _own_cover(s, size)
    closest = int(t[(level - target)[t].argmin()])
    return {"level": float(level[closest]), "target": float(target[closest]), "date": O.day_text(s.base.dates[closest]), "miss": float(level[closest] - target[closest]), "tolerance": TOLERANCE,
            "agrees": bool(abs(level[closest] - target[closest]) <= TOLERANCE), "unmet": float(run.main.unmet[:, run.cell(*s.cell), 0].sum() / 1000), "closes": run.accounting.closes, "largest_error": run.accounting.stocks_mmbbl,
            "path": level}


def _with_responses(s: Setting, size: float) -> dict | None:
    """How much larger the change has to be if the market responds. The responses are the ones that BARREL suggests at the first answer."""
    first = N.run(s.repo, forward(s, size, None), bands=False)
    if not first.levers:
        return None
    most = min(LARGEST if s.q.question == "loss" else 5_000.0, max(4 * size, 1.5 * float((s.flows["demand"] if s.q.question == "demand" else _supply(s))[s.first : s.last + 1].max())))
    found = search(s, first, size, most)
    working = [r for r in first.responses if r.enabled]
    run = N.run(s.repo, forward(s, found if found is not None else most, working), bands=False)
    check = _check(s, run, found if found is not None else most)
    rows = O.lever_rows(run)
    return {"value": found, "tested": most, "level": check["level"], "date": check["date"], "agrees": found is None or check["agrees"], "scenario": run.scenario, "path": check["path"],
            "responses": [{"label": x["label"], "short": O.short_help(x), "volume": x["product_volume"], "peak": x["product_peak"]} for x in sorted(rows, key=lambda x: -x["product_volume"]) if x["product_volume"] > 0.005 and (x["region"], x["product"]) == (s.q.region, s.q.product)]}


def _supply(s: Setting) -> np.ndarray:
    """All supply that a loss can take away, by day, in kb/d."""
    return np.maximum(s.flows["own"], 0.0) + s.flows["imports"] + s.flows["receipts"]


# ---------------------------------------------------------------------------
# Explaining it
# ---------------------------------------------------------------------------
def _answer(s: Setting, cases: Cases, w: Worked, size: float, status: str, method: str, run: N.Run | None, check: dict | None, helped: dict | None) -> dict:
    q, base, drawn = s.q, s.base, w.size[cases.first_draw :]
    # An import rate has an answer either way: where stocks would end above the target, a lower rate than the baseline's is enough.
    before = s.average("imports") if q.question == "imports" else 0.0
    total = lambda x: max(before + float(x), 0.0) if before else max(float(x), 0.0)
    shown = None if status == "out_of_reach" else total(w.size[0] if status == "already" else size)
    low, high = (total(x) for x in np.percentile(drawn, O.BAND))
    reached = float(np.mean(drawn <= 0)) * 100
    days = len(s.flows["stock"]) if check is None else min(len(check["path"]), len(s.flows["stock"]))
    days = min(days, s.last + AFTER + 1)
    scratch = replace(s.ctx, book=Book(q.overrides), warnings=[])               # what could cover the need uses yields that do not move the answer, so they are no assumptions of it
    options = [x for x in O.supply_options(scratch, q.region, q.product, size) if q.question == "supply" or x["type"] == {"imports": "imports", "production": "runs"}[q.question]] if s.kind.adds and size > NOTHING else []
    compare = _comparisons(s, shown if before and shown is not None else size)
    limit = _at_limit(s, w, size, status) if q.limit_kbd else None
    result = {
        "question": q.question, "title": s.kind.ask.format(fuel=FUEL[q.product], place=PLACE[q.region], target=s.goal), "status": status, "method": method,
        "region": q.region, "product": q.product, "target": s.target, "target_name": s.goal,
        "answer": {"label": s.kind.noun, "value": shown, "unit": "kb/d", "low": low, "high": high, "baseline": before if q.question == "imports" else None, "change": size if status != "out_of_reach" else None,
                   "volume": size * (s.last - s.first - s.late + 1) / 1000 if status != "out_of_reach" else None, "data_class": DataClass.SCENARIO.value},
        "timing": {"start": O.day_text(base.dates[s.first]), "end": O.day_text(base.dates[s.last]), "days": s.last - s.first + 1, "counts_from": O.day_text(base.dates[int(s.counts[0])]), "counts_to": O.day_text(base.dates[s.last]), "note": s.hold_note},
        "deciding": {"date": O.day_text(base.dates[w.when]), "stocks": w.stock, "target": w.target, "days": w.force},
        "equation": equation(s, w, size, status == "solved" and method == "search"), "with_responses": helped and {k: v for k, v in helped.items() if k not in {"path", "scenario"}} | {"scenario": helped["scenario"].model_dump(mode="json")},
        "comparisons": compare, "options": options, "limit": limit,
        "range": {"level": 80, "draws": cases.draws, "already_pct": reached, "covers": "The baseline's own errors from the same time of year since 2010" + (", and past demand for the same months" if s.target == "cover" else "") + ".",
                  "leaves_out": "The length of the change and the target, which you set. Responses, prices and other events."},
        "sensitivity": _sensitivity(s, cases, w, total, shown if shown is not None else 0.0), "curve": _curve_rows(s, w, before),
        "paths": _paths(s, days, check, helped), "assumptions": O.assumption_rows(s.ctx.book),
        "scenario": run.scenario.model_dump(mode="json") if run is not None and status == "solved" else None,
        "check": {k: v for k, v in check.items() if k != "path"} if check else None,
        "starting_point": f"The scenario “{s.start.name}”, with no response." if s.start else "The baseline.",
        "warnings": _warnings(s, run), "limits": list(LIMITS), "data_class": DataClass.SCENARIO.value,
    }
    result["headline"], result["sentences"], result["facts"] = _sentences(s, w, result, helped, check)
    return result


LIMITS = (
    "The change is the same size on every day. Real losses and extra supply come in uneven steps.",
    "The answer is about one region as a whole. A shortage inside part of it would show earlier.",
    "BARREL does not model prices. In a real shortage, prices would change demand and bring other barrels in.",
    O.NO_INSTRUCTIONS,
)


def _warnings(s: Setting, run: N.Run | None) -> list[str]:
    out = list(dict.fromkeys([*s.ctx.warnings, *(run.ctx.warnings if run else [])]))
    if s.value("reverse.stocks"):
        out.append("You moved the starting stocks. A scenario opened from this answer starts from BARREL's own path, so its stocks differ by that amount.")
    used = {*s.ctx.book.items, *(run.ctx.book.items if run else [])}
    return out + [f"You changed an assumption that this test does not use: {o.id}." for o in s.q.overrides if o.id not in used]


def _comparisons(s: Setting, size: float) -> list[dict]:
    """Flows that give the answer a sense of scale."""
    q, base, (r, p), rows = s.q, s.base, s.cell, []

    def add(label: str, value: float, note: str = "") -> None:
        if value > NOTHING:
            rows.append({"label": label, "value": float(value), "unit": "kb/d", "share_pct": 100 * size / float(value), "note": note})

    own = "field_production" if q.product == "CRUDE" else "refinery_production"
    start = "in the starting scenario" if s.start else "in the baseline"
    if q.question == "loss":
        add(f"All supply {start}", float(_supply(s)[s.first : s.last + 1].mean()), "Production, imports and receipts from other regions.")
        for key, label in (("receipts", "Receipts from other regions"), ("own", "Production"), ("imports", "Imports")):
            add(label, s.average(key))
    elif q.question == "demand":
        add(f"Demand {start}", s.average("demand"))
        add("Highest month of demand in five years", base.most(base.highest["product_supplied"])[r, p])
    elif q.question == "supply":
        add(f"All supply {start}", float(_supply(s)[s.first : s.last + 1].mean()), "Production, imports and receipts from other regions.")
    elif q.question == "imports":
        add(f"Imports {start}", s.average("imports"))
        add("Highest month of imports in five years", base.most(base.highest["imports"])[r, p])
    else:
        add(f"Production {start}", s.average("own"))
        add("Highest month of production in five years", base.most(base.highest[own])[r, p])
    return rows


def _at_limit(s: Setting, w: Worked, size: float, status: str) -> dict:
    """What the largest change that the user allows would do on the deciding day."""
    limit, sign = float(s.q.limit_kbd), 1 if s.kind.adds else -1
    enough = status == "already" or (status == "solved" and size <= limit)
    level = w.stock + sign * limit * w.force * (1 - _blend(s)) / 1000
    target = w.target + _own_cover(s, limit)
    gap, side = abs(level - target), "above" if level > target else "below"
    if s.kind.adds:
        note = f"Your limit of {show(limit)} kb/d is enough." if enough else f"Your limit of {show(limit)} kb/d is not enough. On {s.day(w.when)} stocks would be {O.volume(level)}, {O.volume(gap)} {side} the target."
    else:
        note = (f"The answer is within your limit of {show(limit)} kb/d, so a change that you allow would take stocks to the target." if enough else
                f"A change at your limit of {show(limit)} kb/d would not take stocks to the target. On {s.day(w.when)} they would be {O.volume(level)}, {O.volume(gap)} {side} it.")
    return {"limit": limit, "within": enough, "level": level, "target": target, "date": O.day_text(s.base.dates[w.when]), "note": note}


def equation(s: Setting, w: Worked, size: float, searched: bool = False) -> dict:
    """The equation in words and with its numbers, in thousand barrels, so that anyone can check it by hand."""
    q, book = s.q, s.ctx.book.items
    stock, goal, n = 1000 * w.stock, 1000 * w.target, w.force
    kb = lambda x: f"{x:,.0f}"
    cover, demand = s.target == "cover", 0.0
    begin = "starting stocks" if s.start else "baseline stocks"
    terms = [{"label": f"{begin[0].upper()}{begin[1:]} on {s.day(w.when, True)}", "value": stock, "unit": "thousand barrels"}]
    if cover:
        days = s.value("reverse.target")
        demand = goal / days
        terms += [{"label": "Target days of supply", "value": days, "unit": "days"}, {"label": f"{'Refinery runs' if q.product == 'CRUDE' else 'Demand'} on that day", "value": demand, "unit": "kb/d"}]
        target, target_words = f"{show(days)} × {demand:,.1f}", f"days of supply × {'refinery runs' if q.product == 'CRUDE' else 'demand'}"
    else:
        terms.append({"label": f"Target: {s.goal}", "value": goal, "unit": "thousand barrels"})
        target, target_words = kb(goal), "target"
    terms.append({"label": f"Days since the change began, on {s.day(w.when)}", "value": n, "unit": "days"})
    top = f"{target} − {kb(stock)}" if s.kind.adds else f"{kb(stock)} − {target}"
    top_words = f"{target_words} − {begin}" if s.kind.adds else f"{begin} − {target_words}"
    bottom, bottom_words, blend, more = show(n), "days", _blend(s), []
    if q.question == "demand" and q.product == "GASOLINE":
        bottom, bottom_words = f"{show(n)} × (1 − {blend:.3f})", "days × (1 − ethanol share)"
        terms.append({"label": "Ethanol share of gasoline demand", "value": 100 * blend, "unit": "%"})
        more.append("Ethanol is not part of gasoline stocks, so it covers its share of the extra demand.")
    if q.question == "demand" and cover:
        bottom, bottom_words = f"({bottom} + {show(s.value('reverse.target'))})", f"({bottom_words} + days of supply)"
        more.append("Days of supply are in both parts, because extra demand also raises the stock that a day of supply needs.")
    elif "×" in bottom:
        bottom, bottom_words = f"({bottom})", f"({bottom_words})"
    raw = (goal - stock if s.kind.adds else stock - goal) / (n * (1 - blend) + (s.value("reverse.target") if cover and q.question == "demand" else 0.0)) if n else 0.0
    left, left_words = f"({top}) ÷ {bottom}", f"({top_words}) ÷ {bottom_words}"
    if q.question == "imports":
        now = s.average("imports")
        terms.append({"label": f"Average imports {'in the starting scenario' if s.start else 'in the baseline'}", "value": now, "unit": "kb/d"})
        left, left_words, raw = f"{now:,.1f} + {left}", f"imports before + {left_words}", now + raw
    lines = [{"words": f"{s.kind.noun} = {left_words}", "numbers": f"{left} = {kbd(raw)}".replace("= -", "= −")}]
    if q.question == "production" and q.product != "CRUDE" and size > 0:
        rate = book[f"yield.{q.region}.{q.product}"].central
        terms.append({"label": f"{area_name(q.region)} {FUEL[q.product]} yield", "value": rate, "unit": "%"})
        lines.append({"words": "Extra crude runs = extra production ÷ yield", "numbers": f"{kbd(size).removesuffix(' kb/d')} ÷ {rate / 100:.3f} = {kbd(size / rate * 100)}"})
    if size <= 0:
        more.append("The result is negative because stocks are already past the target." if not s.kind.adds else "The rate is lower than in the baseline, because stocks are already above the target." if q.question == "imports" else
                    "The result is negative because stocks are already above the target.")
    if searched:
        more.append("A limit in the scenario engine breaks this equation here, so the engine searched for the answer itself. The two numbers differ.")
    pick = "The target counts on one day, so that day decides." if len(s.counts) == 1 else f"BARREL solves this for every day that counts and keeps the {'largest' if s.kind.adds else 'smallest'} answer. That is the one for {s.day(w.when)}."
    return {"lines": lines, "terms": terms, "explanation": " ".join([pick, *more])}


def _sensitivity(s: Setting, cases: Cases, w: Worked, total: Any, base: float) -> dict:
    rows = []
    for n, a in enumerate(cases.alone):
        ends = [w.size[2 + 2 * n], w.size[3 + 2 * n]]
        if not np.isfinite(ends).all():
            continue
        low, high = (total(x) for x in ends)
        if abs(high - low) > max(0.5, 0.004 * base):
            rows.append({"id": a.id, "label": a.label, "low": {"input": O.amount(a.low, a.unit), "result": low}, "high": {"input": O.amount(a.high, a.unit), "result": high}, "swing": abs(high - low)})
    rows.sort(key=lambda x: -x["swing"])
    return {"region": s.q.region, "product": s.q.product, "measure": s.kind.noun, "unit": "kb/d", "base": base, "rows": rows, "left_out": 0}


def _curve_rows(s: Setting, w: Worked, before: float) -> dict:
    """The answer against the length of the change. Very short changes need huge sizes, so the curve starts where the answer is within five times the one asked for."""
    n = np.arange(1, len(w.curve) + 1)
    asked = w.curve[min(s.last - s.first, len(w.curve) - 1)]
    keep = np.isfinite(w.curve) & ((w.curve <= max(5 * asked, 100.0)) | (n >= s.last - s.first + 1))
    return {"x": "Days that the change lasts", "y": s.kind.noun, "unit": "kb/d", "days": n[keep].tolist(), "dates": [O.day_text(s.base.dates[s.first + k - 1]) for k in n[keep]], "values": np.round(before + w.curve[keep], 2).tolist(),
            "note": "Each point answers the same question for another length." + ("" if s.hold is None or not s.kind.adds else f" The target still counts from {s.day(s.hold)}.")}


def _paths(s: Setting, days: int, check: dict | None, helped: dict | None) -> dict:
    """Stocks before and after the change, for the chart."""
    line = lambda a: [None if not np.isfinite(x) else round(float(x), 4) for x in a[:days]]
    target, t = np.full(len(s.flows["stock"]), np.nan), s.counts
    target[t] = _reference(s)[t]
    after = check["path"] if check else s.flows["shown"] + s.value("reverse.stocks")
    after = after[:days]
    low, high = after + s.value(N.BASELINE_ERROR) * (O.baseline_band(s.repo, s.base, days - 1)[:, :, R[s.q.region], P[s.q.product]] - s.base.stocks[:days, *s.cell])
    low, high = np.minimum(np.maximum(low, s.base.floor[s.cell]), after), np.maximum(high, after)          # the band holds the path and stops at the lowest level on record
    return {"unit": "MMbbl", "dates": [O.day_text(d) for d in s.base.dates[:days]], "start": line(s.flows["shown"] + s.value("reverse.stocks")), "result": line(after), "with_responses": line(helped["path"]) if helped else None,
            "target": line(target), "low": line(low), "high": line(high)}


def _sentences(s: Setting, w: Worked, x: dict, helped: dict | None, check: dict | None) -> tuple[str, list[str], list[dict]]:
    """The answer in one sentence, what belongs to it in sentences, and the same as labels with figures. The 80% band stands beside the answer itself."""
    q, name, fuel, place = s.q, s.name, FUEL[s.q.product], PLACE[s.q.region]
    upper = lambda text: text[0].upper() + text[1:]
    start, length = s.day(s.first), s.last - s.first + 1
    span = f"for {length} days from {start}" if length > 1 else f"on {start}"
    path = "starting scenario" if s.start else "baseline"
    size, goal, when = x["answer"]["change"], s.goal, s.day(w.when)
    level = O.volume(w.target) + ("" if s.target == "level" else f", {'which is ' if s.target == 'cover' else ''}{goal}" + (" for that week" if s.target.startswith("five_year") else ""))
    out, facts = [], []

    def say(full: str, label: str = "", short: str = "") -> None:
        out.append(full)
        if label:
            facts.append({"id": label.lower().replace(" ", "_"), "label": label, "text": short})

    if s.target_note:
        say(s.target_note, "Target", s.target_why)
    if x["status"] == "already":
        if s.kind.adds:
            head = f"No {s.kind.noun.lower() if q.question != 'imports' else 'extra imports'} {'are' if q.question == 'imports' else 'is'} needed. In the {path}, {name} stocks are {O.volume(w.stock)} on {when}, {O.volume(w.stock - w.target)} above the target of {O.volume(w.target)}."
            if q.question == "imports":
                rate, now = kbd(x["answer"]["value"]), kbd(x["answer"]["baseline"])
                say(f"An import rate of {rate} would be enough, against {now} in the {path}.", "Enough", f"{rate}, against {now} in the {path}")
            if len(s.counts) > 1:
                say(f"That is the closest day between {s.day(int(s.counts[0]))} and {s.day(s.last)}.", "Closest day", f"{when}, of all days from {s.day(int(s.counts[0]))} to {s.day(s.last)}")
        else:
            head = f"No {'loss' if q.question == 'loss' else 'extra demand'} is needed. In the {path}, {name} stocks are already {O.volume(w.stock)} on {when}, {'at' if w.target - w.stock < 0.05 else f'{O.volume(w.target - w.stock)} below'} {goal}{' for that week' if s.target.startswith('five_year') else ''}."
            floor = float(s.base.floor[s.cell])
            if s.target != "record_low" and w.stock > floor:
                say(f"The lowest level on record is {O.volume(floor)}. Choose it as the target to see how much more it would take.", "Lowest on record", f"{O.volume(floor)}. Choose it as the target to see how much more it would take")
        return head, out, facts
    if x["status"] == "out_of_reach":
        head = f"No {s.kind.noun.lower()} {span} takes {name} stocks to {goal}."
        if q.question == "loss":
            supply = x["comparisons"][0]["value"] if x["comparisons"] else 0.0
            lowest = f"{O.volume(check['level'])} on {s.day(int((pd.Timestamp(check['date']) - s.base.origin).days))}"
            say(f"Losing all {show(round(supply))} kb/d of supply would leave them at {lowest}, against a target of {O.volume(check['target'])}.", "With no supply", f"{lowest}, against a target of {O.volume(check['target'])}")
        return head, out, facts

    rate = kbd(size)
    if q.question == "loss":
        head = f"{upper(place)} would have to lose {rate} of {fuel} supply {span} before stocks fall to {level}. That happens on {when}."
        if x["comparisons"]:
            share = x["comparisons"][0]["share_pct"]
            part = f"{share:.{0 if share >= 10 else 1}f}% of all supply in the {path}"
            say(f"That is {part}, and {O.volume(x['answer']['volume'])} in total.", "Share of supply", f"{part}, {O.volume(x['answer']['volume'])} in total")
    elif q.question == "demand":
        head = f"{upper(place)} can absorb {rate} of extra {fuel} demand {span} before stocks fall to {level}. That happens on {when}."
        if x["comparisons"]:
            part = f"{x['comparisons'][0]['share_pct']:.1f}% more than demand in the {path}"
            say(f"That is {part}, and {O.volume(x['answer']['volume'])} in total.", "Against demand", f"{part}, {O.volume(x['answer']['volume'])} in total")
    elif q.question == "supply":
        head = f"{upper(place)} needs {rate} of extra {fuel} supply {span} to keep stocks at or above {goal}."
        say(f"The hardest day is {when}: stocks would be {O.volume(w.stock)}, {O.volume(w.target - w.stock)} short of the target.", "Hardest day", f"{when}, with stocks of {O.volume(w.stock)}, {O.volume(w.target - w.stock)} short of the target")
    elif q.question == "imports":
        head = f"{upper(place)} needs to import {kbd(x['answer']['value'])} of {fuel} {span} for stocks to end at {level}."
        say(f"That is {rate} more than imports in the {path}. Without it, stocks would end at {O.volume(w.stock)}.", "Against imports", f"{rate} more than in the {path}, which ends at {O.volume(w.stock)}")
    else:
        head = f"{upper(place)} needs to produce {rate} more {fuel} {span} to bring stocks to {level}."
        say(f"Without it, stocks would be {O.volume(w.stock)} on {when}, {O.volume(w.target - w.stock)} lower.", "Without it", f"{O.volume(w.stock)} on {when}, {O.volume(w.target - w.stock)} lower")

    if helped:
        if helped["value"] is None:
            say(f"With the responses BARREL suggests, stocks would stay at {O.volume(helped['level'])} or more, even with {show(round(helped['tested']))} kb/d.", "With responses", f"stocks stay at {O.volume(helped['level'])} or more, even with {show(round(helped['tested']))} kb/d")
        elif helped["value"] - size > 0.5:
            names = O.listed([r["label"][0].lower() + r["label"][1:] for r in helped["responses"][:2]]) if helped["responses"] else ""
            can = "it would take" if q.question == "loss" else "it could absorb"
            say(f"With the responses BARREL suggests, {can} {kbd(helped['value'])}." + (f" The largest {'are' if len(helped['responses']) > 1 else 'is'} {names}." if names else ""),
                "With responses", kbd(helped['value']) + (f", mostly {O.listed([r['short'] for r in helped['responses'][:2]])}" if names else ""))
        else:
            say("The responses BARREL suggests start too late to change this.", "With responses", "the same, because they start too late")
    if s.kind.adds:
        room_there = _room_sentence(s, x, size)
        say(room_there, "Room for it", room_there.rstrip("."))
    elif check and check["unmet"] > 0.05:
        until = s.day(min(s.last + AFTER, MAX_DAYS))
        say(f"If nobody replaced the barrels, stocks would run dry later, and {O.volume(check['unmet'])} of demand would go unmet by {until}.", "If nobody responds", f"{O.volume(check['unmet'])} of demand unmet by {until}")
    if (x["range"]["already_pct"]) >= 10:
        word = "met" if s.kind.adds else "reached"
        say(f"The baseline has been wrong before. In {x['range']['already_pct']:.0f}% of past cases, the target would be {word} with no change at all. Eight in ten answers lie between {show(round(x['answer']['low']))} and {show(round(x['answer']['high']))} kb/d.",
            "Baseline's own error", f"in {x['range']['already_pct']:.0f}% of past cases, stocks " + ("met the target without it" if s.kind.adds else f"fell this far with no {'loss' if q.question == 'loss' else 'extra demand'} at all"))
    else:
        say(f"The baseline has been wrong before. With its past errors, eight in ten answers lie between {show(round(x['answer']['low']))} and {show(round(x['answer']['high']))} kb/d.")
    if x["limit"]:
        say(x["limit"]["note"], "Your limit", x["limit"]["note"].rstrip("."))
    return head, [t for t in out if t], [f for f in facts if f["text"]]


def _room_sentence(s: Setting, x: dict, size: float) -> str:
    """Whether the last five years show room for this much."""
    q = s.q
    if q.question == "imports":
        best = float(s.ctx.base.most(s.ctx.base.highest["imports"], s.ctx.days)[s.cell])
        return f"The highest month of the last five years at this time of year was {show(round(best))} kb/d, {'so history supports this rate' if best >= x['answer']['value'] else 'so this would be a new high'}."
    if q.question == "production":
        if q.product == "CRUDE":
            best = float(s.base.most(s.base.highest["field_production"])[s.cell])
            return f"The highest month of the last five years was {show(round(best))} kb/d."
        rate, u = s.value(f"yield.{q.region}.{q.product}"), s.base.utilization.loc[q.region]
        crude = size / rate * 100
        space = room(s.ctx.base, "runs", q.region, q.product, None, s.ctx.days)
        points = f", or {show(round(100 * crude / u['capacity'], 1))} points of utilization" if not pd.isna(u["capacity"]) else ""
        return f"At the usual yield of {rate:.1f}%, that takes {show(round(crude))} kb/d more crude{points}. Refineries there have room for {show(round(space.size))} kb/d before they pass their best four weeks of the last five years."
    options = x["options"]
    enough = [o for o in options if o["enough"]]
    if enough:
        best = enough[0]
        return f"{best['label']} could cover it alone. At this time of year, the last five years show room for {show(round(best['room']))} kb/d there."
    if options and sum(o["room"] for o in options if o["type"] != "runs") >= size:
        return "No single source has shown that much room in the last five years, but imports, exports and other regions together have."
    return "The last five years do not show that much room in imports, exports and receipts from other regions together."
