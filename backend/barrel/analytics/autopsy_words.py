"""The building blocks of an autopsy: statements, tables, steps, and the phrases that the steps share.

Every sentence is built from the numbers that travel with it. A reading always says "that fits" and
never "that proves".
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..core.taxonomy import REGIONS, DataClass
from . import brief_text as X
from . import events as E
from . import flow_data as FD
from .autopsy_evidence import Evidence
from .autopsy_paths import ABNORMAL
from .autopsy_series import PRICE_YEARS, Quote, Track
from .lineage import series_ref

MOST_FACTS = 4
MANY_TIMES = 20                         # beyond this, the exact multiple says no more
NO_SOURCE = "No source in the library names a cause here. What moved together is association, not proof."
MOVE_SOURCES = "These sources speak about documented events of the same weeks. None of them speaks about this move."


# ---------------------------------------------------------------------------
# Statements, tables and steps
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Point:
    """One statement in one of the three columns."""

    text: str
    basis: str                          # data | fact | reading | source | comparison
    data_class: DataClass | None = None
    ref: str | None = None              # lineage of the main number
    date: str | None = None             # the week, month or day that it describes
    public: str | None = None           # when EIA or the source published it
    source: E.Source | None = None


@dataclass(frozen=True)
class Cell:
    value: float | None = None
    text: str | None = None             # for dates and words
    data_class: DataClass | None = None
    ref: str | None = None


@dataclass(frozen=True)
class Table:
    title: str
    columns: list[tuple[str, str | None]]                           # heading, and the unit unless each row has its own
    rows: list[tuple[str, str | None, str | None, list[Cell]]]      # name, unit, id of its chart line, one cell for each column


@dataclass
class Step:
    id: str
    title: str
    question: str
    finding: str
    data: list[Point]
    meaning: list[str]
    cause: list[Point]
    no_cause: str | None = None         # why the third column is empty, or what limits it
    tables: list[Table] = field(default_factory=list)
    lines: list[str] = field(default_factory=list)          # charts that belong to the step


# ---------------------------------------------------------------------------
# Phrases
# ---------------------------------------------------------------------------
def week_text(week: pd.Timestamp) -> str:
    return f"the week to {X.day(week)}"


def weeks_text(n: int) -> str:
    return f"{X.count(n)} week{'' if n == 1 else 's'}"


def place(region: str) -> str:
    """A region inside a sentence: "the Gulf Coast", "New England", "Cushing"."""
    return "Cushing" if region == "CUSHING" else REGIONS[region].short if region == "P1A" else FD.in_text(region)


def located(where: str) -> str:
    """"on the Gulf Coast", "in the Midwest", "at Cushing"."""
    return f"{'at' if where == 'Cushing' else 'on' if where.endswith('Coast') else 'in'} {where}"


def multiple(x: float) -> str:
    """"17 times", "1.8 times"."""
    return f"more than {MANY_TIMES} times" if x > MANY_TIMES else f"{x:.{0 if x >= 2 else 1}f} times"


def begin(t: Track) -> str:
    """The name of a figure at the start of a sentence."""
    return X.capital(t.name)


def their(t: Track) -> str:
    return "their" if t.plural else "its"


def names(ev: Evidence, events: list[E.Event]) -> str:
    """"Hurricane Rita (24 September 2005) and …"."""
    return X.join([f"{ev.title(e)} ({X.day(pd.Timestamp(e.start))})" for e in events])


# ---------------------------------------------------------------------------
# Gaps
# ---------------------------------------------------------------------------
def gap_text(gap: float, unit: str, expected: float | None = None) -> str:
    """"7.1 MMbbl (12%) below"."""
    share = f" ({abs(100 * gap / expected):.0f}%)" if expected and unit != "%" and 0.005 <= abs(gap / expected) <= 5 else ""
    return f"{X.amount(gap, unit)}{share} {'above' if gap > 0 else 'below'}"


def gap(t: Track, h: int | None = None) -> str:
    """The gap of one week in words, or the widest gap."""
    h = t.path.worst if h is None else h
    return gap_text(float(t.path.gap[h]), t.unit, float(t.path.expected[h]))


def strength(t: Track, h: int | None = None) -> float:
    """The gap of one week, or the widest gap, as a multiple of the band. Zero when it is not known."""
    h = t.path.worst if h is None else h
    return 0.0 if h is None or not np.isfinite(t.path.factor[h]) else abs(float(t.path.factor[h]))


def volume(gaps: np.ndarray, first: int, last: int) -> float:
    """MMbbl between a flow and its expected path, over whole weeks."""
    return float(np.nansum(gaps[first: last + 1])) * 7.0 / 1000.0


def calm(t: Track) -> str:
    """What a figure did that did not leave its path."""
    far = strength(t, t.path.widest)
    if far < 1:
        return f"stayed near {their(t)} expected path"
    return f"strayed from {their(t)} expected path, but {'by too little to matter' if far >= ABNORMAL else 'not far enough to call it abnormal'}"


# ---------------------------------------------------------------------------
# Statements about one figure
# ---------------------------------------------------------------------------
def at(ev: Evidence, t: Track, h: int | None, text: str, data_class: DataClass | None = None) -> Point:
    """A statement about one figure in one week. ``h`` counts weeks after the event from 0, and None is the last week before it."""
    week = ev.base if h is None else ev.weeks[h]
    return Point(text, "data", data_class or t.data_class, series_ref(t.key, week) if t.key else None, f"{week:%Y-%m-%d}", ev.published(week))


def prior(t: Track, h: int) -> float:
    return t.last if h == 0 else float(t.path.actual[h - 1])


def off_path(ev: Evidence, t: Track, h: int | None = None) -> Point:
    """"Gulf Coast refinery utilization was 60.7% in the week to 8 September 2017, 34.3 points below its expected path."."""
    h = t.path.worst if h is None else h
    text = f"{begin(t)} {'were' if t.plural else 'was'} {X.level(float(t.path.actual[h]), t.unit)} in {week_text(ev.weeks[h])}, {gap(t, h)} {their(t)} expected path."
    return at(ev, t, h, text, DataClass.ESTIMATED)


def on_path(ev: Evidence, t: Track) -> Point:
    """A figure that did not leave its path, or that jumps about too much to judge. Say how far it strayed at most."""
    h = t.path.widest
    if h is None:
        return at(ev, t, 0, f"EIA has no figures for {t.name} in these weeks.")
    if t.steady:
        text = (f"{begin(t)} {calm(t)}. The widest gap was {gap(t, h)} it, in {week_text(ev.weeks[h])}. "
                f"That far ahead, one earlier forecast in five missed by more than {X.amount(float(t.path.band[h]), t.unit)}.")
        return at(ev, t, h, text, DataClass.ESTIMATED)
    why = "because EIA has too little earlier data" if t.path.false_alarms is None else "because it left its path too often in the five years before"
    moved = X.moved(begin(t), t.path.actual[h] - prior(t, h), float(t.path.actual[h]), t.unit, t.plural)
    return at(ev, t, h, f"{moved} in {week_text(ev.weeks[h])}, the widest gap to {their(t)} expected path. BARREL does not judge this figure, {why}.", DataClass.ESTIMATED)


def followed(ev: Evidence, t: Track) -> Point:
    """How a figure stood to its path: far off it, or near it."""
    return off_path(ev, t) if t.abnormal(ev.limit) else on_path(ev, t)


# ---------------------------------------------------------------------------
# Table cells
# ---------------------------------------------------------------------------
def number(x) -> float | None:
    return None if x is None or not np.isfinite(x) else round(float(x), 3)


def cell(ev: Evidence, t: Track, value: float, h: int | None = None) -> Cell:
    """A published value in one week, with a link to its series."""
    week = ev.base if h is None else ev.weeks[h]
    return Cell(number(value), None, t.data_class, series_ref(t.key, week) if t.key else None)


def est(x) -> Cell:
    return Cell(number(x), None, DataClass.ESTIMATED)


def der(x) -> Cell:
    return Cell(number(x), None, DataClass.DERIVED)


def on(day: pd.Timestamp) -> Cell:
    return Cell(None, X.day(day))


# ---------------------------------------------------------------------------
# Sources
# ---------------------------------------------------------------------------
def facts(ev: Evidence, step: str) -> list[Point]:
    """What sources reported, in order of date."""
    found = sorted(ev.facts.get(step, []), key=lambda pair: pair[1].date)
    if len(found) > MOST_FACTS:                                          # keep the ones nearest to the event
        near = sorted(found, key=lambda pair: abs((pd.Timestamp(pair[1].date) - ev.subject.start).days))[:MOST_FACTS]
        found = [pair for pair in found if pair in near]
    return [Point(_about(ev, e) + E.say(f), "fact", DataClass.REPORTED, None, f.date, f.public, f.source) for e, f in found]


def claims(ev: Evidence, step: str) -> list[Point]:
    """Sources that name a cause."""
    return [Point(_about(ev, e) + c.statement, "source", None, None, None, c.source.published, c.source) for e, c in ev.claims.get(step, [])]


def _about(ev: Evidence, e: E.Event) -> str:
    """For a move, say which documented event a source speaks about."""
    return "" if ev.subject.event else f"{ev.title(e)}: "


def why_empty(ev: Evidence, cause: list[Point], otherwise: str = NO_SOURCE) -> str | None:
    """What to say about the third column: why it is empty, or what limits it."""
    if not cause:
        return otherwise
    return MOVE_SOURCES if ev.subject.move and any(p.basis == "source" for p in cause) else None


# ---------------------------------------------------------------------------
# Prices
# ---------------------------------------------------------------------------
def price_moved(q: Quote) -> str:
    """The largest change in words: "rose $4.32/bbl"."""
    change = q.change(q.peak)
    return "did not change" if not change else f"{'rose' if change > 0 else 'fell'} {money(q, change, X.amount)}"


def matched(q: Quote) -> str:
    """How many earlier stretches of the same length saw as large a change for their time: "26% of the stretches of 25 trading days in the five years before"."""
    share = "no stretch" if q.rare == 0 else "fewer than 1% of the stretches" if q.rare < 1 else f"{q.rare:.0f}% of the stretches"
    span = weeks_text(q.window) if q.kind == "retail" else f"{q.window} trading days"
    past = f"the {X.count(PRICE_YEARS)} years before" if len(q.earlier) >= 45 * PRICE_YEARS else "the years before"           # some prices began in 2006
    return f"{share} of {span} in {past}"


def money(q: Quote, x: float, words) -> str:
    """Pump prices with two decimals, as people read them. Spot prices as traders quote them."""
    return f"${abs(x):.2f}/gal" if q.kind == "retail" else words(x, q.unit)
