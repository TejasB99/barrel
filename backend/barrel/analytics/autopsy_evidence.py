"""The evidence behind an autopsy: the subject, the figures near it, other events of the time, and what sources say.

``subject`` finds a documented event or a large move, and chooses the product and the region that show
it best. ``Evidence`` then collects everything that the ten steps read. Each part is worked out once,
when a step first asks for it. It also decides what can belong to the story: which places, which weeks and
which prices.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from functools import cached_property

import numpy as np
import pandas as pd

from ..core.calendar import release_for
from ..core.taxonomy import CORE_PRODUCTS, PADDS, PRODUCTS, REFINING_DISTRICTS, REGIONS, find_region
from ..store.curated import MissingTable
from ..store.repo import Repo
from . import autopsy_links as L
from . import autopsy_paths as AP
from . import brief_text as X
from . import events as E
from . import moves as V
from . import pricing as P
from . import replay as R
from . import signal_features as F
from .autopsy_series import BEFORE, Monthly, Quote, Reader, Track, districts, quotes, routes
from .seasonality import snapshot, usual_before

LEAST, MOST, SETTLE = 26, 60, 13        # weeks to follow: at least, at most, and after a documented end
EARLY = 8                               # weeks in which a sudden shock shows in the weekly figures
SOON, LATER = 25, 65                    # trading days in which prices answer: a sudden event, and any other
AFTERMATH = pd.Timedelta(days=14)       # after the end of a sudden event, in which monthly routes can still show it
SMALL_REGION = 0.10                     # of the country; one plant or one port decides the figures of a smaller region
#: Kinds of event that strike without warning. Accidents and planned projects share the other two categories.
SUDDEN, MIXED = {"hurricane", "winter_storm", "fire", "outage"}, {"pipeline", "refinery"}
#: Kinds of market event that start a story of their own. Releases, waivers and sanctions mostly answer one.
SHOCKS = SUDDEN | {"pipeline", "geopolitical", "demand"}
#: Kinds that go on until somebody says that they are over. A new law or a closed plant is simply the new normal.
LASTING = {"geopolitical", "demand", "logistics"}
#: Where the product of one region usually goes next, or comes from.
PARTNER = {"P3": "P1C", "P1C": "P3", "P1": "P3", "P1B": "P3", "P1A": "P1B", "P2": "P3", "P4": "P2"}
#: Prices of a region that the usual set of the product lacks.
LOCAL_PRICES = {("GASOLINE", "P5"): ("GASOLINE_LA",), ("DISTILLATE", "P5"): ("DIESEL_LA", "DIESEL_LA_USGC"), ("ULSD", "P5"): ("DIESEL_LA",)}
CAPACITY_REPORT = "https://www.eia.gov/petroleum/refinerycapacity/"


# ---------------------------------------------------------------------------
# The subject
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Subject:
    """What the autopsy looks at."""

    id: str
    title: str
    kind: str                           # event | stocks | price
    start: pd.Timestamp                 # the first day on which it can have begun, so that nothing before it holds a part of the effect
    end: pd.Timestamp | None            # the last day on which it can have ended
    product: str
    region: str                         # where the story is told: the United States, a PADD, a sub-PADD or Cushing
    area: str                           # the PADD around it, because EIA publishes weekly flows only by PADD
    felt: tuple[str, ...]               # other regions that the library names
    products: tuple[str, ...]           # choices that make sense here
    regions: tuple[str, ...]
    event: E.Event | None = None
    move: V.Move | None = None


def subject(repo: Repo, library: E.Library, id: str, product: str | None = None, region: str | None = None) -> Subject:
    """Find the event or the move, and choose the product and the region that show it best."""
    if id.startswith("move:"):
        return _from_move(V.find(repo, id), product, region)
    e = library.find(id)
    told = E.known(e, E.last_day(repo.as_of)) if repo.as_of is not None else None
    if repo.as_of is not None and (told is None or told.start is None):
        raise LookupError("This event was not public yet at the date that you are viewing.")
    if e.category == "sale":
        raise ValueError("A sale changes the owner of a refinery, not the supply of oil, so there is nothing to investigate.")
    main = _choose_product(product, _main_product(e, hindsight=told is None))
    where = _choose_region(region, main, e.regions[:1] if told else e.regions)
    felt = () if told else tuple(r for r in e.regions if r != where and r in REGIONS)
    products = tuple(p for p in F.SIGNAL_PRODUCTS if E.concerns(e, p)) or CORE_PRODUCTS
    end = None if told or e.end is None else pd.Timestamp(e.end)
    return Subject(e.code if told else e.id, told.title if told else e.name, "event", pd.Timestamp(e.opens), end, main, where, _area(where), felt,
                   products, _regions(main), event=e)


def _from_move(m: V.Move, product: str | None, region: str | None) -> Subject:
    main = _choose_product(product, m.product)
    where = _choose_region(region, main, (m.region,))
    other = P.SPREADS[m.measure].legs[1:] if m.kind == "price" else ()           # a price difference speaks about both of its markets
    felt = tuple(r for leg, _ in other if (r := V.PLACES.get(P.PRICES[leg].place)) and r != where)
    return Subject(m.id, m.title, m.kind, m.base + pd.Timedelta(days=1), m.week, main, where, _area(where), felt, CORE_PRODUCTS, _regions(main), move=m)


def _main_product(e: E.Event, hindsight: bool = True) -> str:
    """The product whose stocks the library watches most for this event, or its first product with weekly data. People chose what to watch later, so an earlier view leaves that out."""
    keys = [key.split(".") for key in e.watch] if hindsight else []
    watched = Counter(product for _, component, product, *_ in keys if component in {"stocks_end", "stocks_commercial"} and product in F.SIGNAL_PRODUCTS)
    if watched:                                                          # on a tie, a fuel tells more about lost refining, and its autopsy follows crude too
        return max(watched, key=lambda p: (watched[p], p != "CRUDE" and e.category in SUDDEN | MIXED))
    listed = [p for p in e.products if p in F.SIGNAL_PRODUCTS]
    listed = listed or [PRODUCTS[p].parent for p in e.products if p in PRODUCTS and PRODUCTS[p].parent in F.SIGNAL_PRODUCTS]
    fuels = [p for p in listed if p != "CRUDE"] if e.kind == "refinery" else listed
    return (fuels or listed or ["GASOLINE"])[0]


def _choose_product(asked: str | None, usual: str) -> str:
    if asked is None:
        return usual
    if asked not in F.SIGNAL_PRODUCTS:
        raise ValueError(f"EIA has no full weekly balance for {F.product_name(asked)}. "
                         f"Choose from {', '.join(F.product_name(p) for p in F.SIGNAL_PRODUCTS)}.")
    return asked


def _choose_region(asked: str | None, product: str, listed: tuple[str, ...]) -> str:
    has_stocks = lambda r: F.supported(product, r) or (product, r) == ("CRUDE", "CUSHING")
    if asked is not None:
        if not has_stocks(asked):
            raise ValueError(f"EIA publishes no weekly stocks of {F.product_name(product)} for {F.place(asked)}. "
                             f"Choose from {', '.join(F.place(r) for r in _regions(product))}.")
        return asked
    for r in listed:                                                     # a refining district stands for its PADD
        while r is not None and not has_stocks(r):
            r = area.parent if (area := find_region(r)) else None
        if r is not None:
            return r
    return "US"


def _regions(product: str) -> tuple[str, ...]:
    return tuple(r for r in F.MAP_REGIONS if F.supported(product, r)) + (("CUSHING",) if product == "CRUDE" else ())


def _area(region: str) -> str:
    return region if region in F.FULL_REGIONS else find_region(region).parent or "US"


def news_day(e: E.Event) -> pd.Timestamp:
    """The day on which traders heard that an event was on. A storm is news some days before it lands. A closure planned long ahead counts from its start."""
    start = pd.Timestamp(e.opens)
    first = pd.Timestamp(e.first_public) if e.first_public else start
    return first if start - pd.Timedelta(days=30) <= first < start else start


# ---------------------------------------------------------------------------
# Which figures to follow
# ---------------------------------------------------------------------------
def _wanted(s: Subject) -> list[tuple[str, str, str]]:
    """The figures to follow, as (measure, product, region). Crude comes along with a fuel, because refineries tie the two."""
    p, out = s.product, []
    each = lambda *regions: list(dict.fromkeys((*regions, s.area)))
    if p == "CRUDE":
        out += [("stocks", p, r) for r in _regions(p)]
        out += [("production", p, "US"), ("exports", p, "US"), ("spr_release", p, "US")]
        out += [("imports", p, r) for r in each("US", "P1", "P2", "P3", "P5")]
        out += [("runs", p, r) for r in each("US")]
    else:
        out += [("stocks", p, r) for r in _regions(p)]
        out += [("production", p, r) for r in F.FULL_REGIONS]
        out += [("imports", p, r) for r in each("US", "P1", "P3", "P5")]
        out += [("outflow", p, r) for r in each("P1", "P3") if r != "US"]
        out += [("demand", p, "US"), ("exports", p, "US")] if p != "ULSD" else [("exports", p, "US")]
        out += [("stocks", "CRUDE", r) for r in each("US")] + [("exports", "CRUDE", "US"), ("production", "CRUDE", "US"), ("imports", "CRUDE", s.area)]
    return out + [("utilization", "CRUDE", r) for r in F.FULL_REGIONS]


# ---------------------------------------------------------------------------
# Alerts
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Alert:
    """One alert that stood in the last report before the event, or came on in the 13 weeks after it."""

    measure: str
    product: str
    region: str
    side: int                           # +1 high, -1 low
    first: int                          # the report in which it was first on; 0 is the last one before the event
    key: str | None

    @property
    def standing(self) -> bool:
        return self.first == 0

    @property
    def text(self) -> str:
        name = "Cushing crude stocks" if (self.region, self.measure) == ("CUSHING", "stocks") else R.phrase(self.product, self.region, self.measure)
        return f"{X.capital(name)}: far {'above' if self.side > 0 else 'below'} normal"

    @property
    def line(self) -> str:
        """The weekly figure behind it."""
        return f"{'stocks' if self.measure == 'change_4w' else self.measure}.{self.product}.{self.region}"


@dataclass(frozen=True)
class AlertRecord:
    """Alerts as they stood at each report."""

    found: list[Alert]
    usual: float                        # average number that stood in the five years before, or since the alerts begin
    counts: np.ndarray                  # the number that stood after each report of those years

    def share(self, standing: int) -> float:
        """Percent of ordinary weeks with at least so many alerts."""
        return 100.0 * float((self.counts >= standing).mean()) if len(self.counts) else 0.0


# ---------------------------------------------------------------------------
# What sources say
# ---------------------------------------------------------------------------
#: Which step a statement belongs to, by the first pattern that fits. The order matters.
_TOPICS: tuple[tuple[str, re.Pattern], ...] = tuple((step, re.compile(pattern, re.I)) for step, pattern in (
    ("shock", r"\b(gasoline|diesel|oil|fuel) (released|spilled)\b|\bleak(ed)?\b|\b(company|date of the) release"),
    ("before", r"\balready\b|\bbefore the (storm|invasion|event|effect|release)"),
    ("prices", r"price|margin|futures|\$|\bWTI\b|\bBrent\b"),
    ("production", r"shutdown of \w+ refiner|utilization|refinery inputs|crude oil runs"),
    ("stocks", r"stock|inventor|storage|tightness|shortage|days of .*supply|supply of propane"),
    ("movements", r"export|import|ship|pipeline|line to|buyer|strait|reserve|release|supply chain|received"),
    ("production", r"\bruns?\b|throughput|\boutput\b|capacity|yields|outage|shutdowns|stopped refining|at refineries"
                   r"|refiner\w*\b.*\b(shut|ran|cut)\b|refineries shut"),
))
_EFFECT = re.compile(r"\b(?:attributes|links)\s+(.*?)\s+(?:in part\s+)?to\s", re.I)
#: Caveats that change how the figures read: another event in the same weeks, dates that somebody chose, or figures that cannot show the effect.
_READING = re.compile(r"\bmix(es)? (two|three|both|the two)\b|overlap|we chose|our choice|cannot (separate|be credited)|control case|hides? this event|do not (use it|expect|show)|no clear effect"
                      r"|still down|probably added|belong to that event|kept falling|at a time in this period|not the effect of", re.I)


def topic(statement: str) -> str:
    """The step that a statement belongs to. "EIA attributes X to Y" is about X."""
    found = _EFFECT.search(statement)
    for text in ([found[1]] if found else []) + [statement]:
        for step, pattern in _TOPICS:
            if pattern.search(text):
                return step
    return "shock"


# ---------------------------------------------------------------------------
# The level of stocks
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Extreme:
    """The week in which the main stocks stood furthest from the five-year average: the yardstick that most traders use."""

    row: int                            # 0 is the last week before the event
    week: pd.Timestamp
    down: bool
    value: float
    pct: float                          # percent above or below the average in that week
    before: float                       # the same before the event
    share: float | None                 # part of the distance to the average that was there before the event
    back: pd.Timestamp | None           # the first of two weeks in a row as near to the average as before the event
    last: float                         # percent in the last week covered

    @property
    def word(self) -> str:
        return "lowest" if self.down else "highest"


# ---------------------------------------------------------------------------
# The size of a refinery
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Plant:
    """The refining capacity that one refinery can lose or bring back. It limits what its event can explain."""

    size: float                         # kb/d
    share: float                        # percent of the capacity of the PADD around it
    adds: bool                          # a restart brings capacity back
    text: str                           # "The event touched 250 kb/d of crude capacity"
    source: E.Source | None

    def most(self, unit: str, weeks: int = 1) -> float:
        """The largest gap that it can explain: in points of utilization, in kb/d, or in MMbbl after so many weeks."""
        return self.share if unit == "%" else self.size * 7.0 * weeks / 1000.0 if unit == "MMbbl" else self.size


# ---------------------------------------------------------------------------
# All the evidence
# ---------------------------------------------------------------------------
class Evidence:
    """Everything that the ten steps read. The parts are worked out when a step first asks for them."""

    def __init__(self, repo: Repo, library: E.Library, s: Subject):
        self.repo, self.library, self.subject = repo, library, s
        self.whole = repo._base()                                        # scores look at earlier weeks only, so an earlier view can share them
        self.base = s.start - pd.Timedelta(days=(s.start.weekday() - 4) % 7)            # stocks are measured on Friday morning
        latest = repo.latest_period("W")
        length = 0 if s.end is None else (s.end - s.start).days // 7
        self.ahead = min(MOST, max(LEAST, length + SETTLE), (latest - self.base).days // 7)
        if self.ahead < 1:
            raise LookupError(f"The weekly data ends on {F.day(latest)}, before this event could show up in it.")
        self.weeks = pd.date_range(self.base + pd.Timedelta(weeks=1), periods=self.ahead, freq="7D")
        self.day = None if repo.as_of is None else E.last_day(repo.as_of)

    # -- time ---------------------------------------------------------------
    @cached_property
    def seen(self) -> pd.Timestamp:
        """The newest week that EIA had published before the day of the event."""
        week = self.base
        while release_for("W", week.date()).at.date() >= self.subject.start.date():
            week -= pd.Timedelta(weeks=1)
        return week

    def published(self, week: pd.Timestamp) -> str:
        return f"{release_for('W', week.date()).at:%Y-%m-%d}"

    @cached_property
    def sudden(self) -> bool:
        """Whether the event struck without warning. An accident at a pipeline or a refinery has a dated end, and nobody announced it long before."""
        e = self.subject.event
        if e is None or e.category in SUDDEN:
            return e is not None
        soon = e.first_public is not None and pd.Timestamp(e.first_public) >= self.subject.start - pd.Timedelta(days=10)
        return e.category in MIXED and soon and self.subject.end is not None

    @cached_property
    def reach(self) -> int:
        """Weeks in which a change can belong to the event if nothing else happens. Later on, another cause is more likely.

        A plant can stay shut for years, but its loss shows in the first quarter or not at all.
        """
        s = self.subject
        length = 0 if s.end is None else (s.end - s.start).days // 7
        return min(self.ahead, max(EARLY, min(length + 4, SETTLE)) if self.sudden else max(EARLY if s.move else SETTLE, length + 4))

    @cached_property
    def until_shock(self) -> int:
        """Weeks before the next documented shock was news. Without one, all the weeks covered."""
        return self.ahead if self.next_shock is None else int((self.weeks < news_day(self.next_shock)).sum())

    @cached_property
    def limit(self) -> int:
        """Weeks in which a change can belong to the event: up to the week before the next shock was news."""
        return max(1, min(self.reach, self.until_shock))

    # -- place --------------------------------------------------------------
    @cached_property
    def parts(self) -> frozenset[str]:
        """The regions inside the main region."""
        inside = {r.id for r in REGIONS.values() if r.parent == self.subject.region}
        return frozenset(inside | ({"CUSHING"} if self.subject.region == "P2" else set()))

    @cached_property
    def near(self) -> frozenset[str]:
        """Where a change can belong to this story: the main region, the PADD around it, its parts, and the regions that the library names.

        The country counts for the Gulf Coast too, because half of its refineries stand there.
        """
        s = self.subject
        if s.region == "US":
            return frozenset(REGIONS) | {"CUSHING"}
        return frozenset({s.region, s.area, *s.felt, *self.parts, *(("US",) if "P3" in {s.area, *s.felt} else ())})

    @property
    def partner(self) -> str | None:
        """The other end of the usual route. Only its stocks can belong to the story: oil that cannot leave piles up there."""
        return PARTNER.get(self.subject.region)

    @cached_property
    def with_crude(self) -> bool:
        """Whether crude lines belong to the story of a fuel: when the library says so, or when refining there left its path."""
        s = self.subject
        if s.event is not None:
            return E.concerns(s.event, "CRUDE")
        return any(t.group == "refining" and t.region == s.area for t in self.off_path)

    def belongs(self, t: Track) -> bool:
        """Whether a figure can belong to the story. A flow far away that moved in the same weeks says nothing about it."""
        s = self.subject
        if t.region not in self.near:
            return t.region == self.partner and t.group == "stocks" and t.product == s.product
        if not self._large(t):
            return False
        if t.group == "wells" and s.event is not None and "refinery" in (s.event.kind, s.event.category):
            return False                                                 # a fire at a refinery does not stop wells
        return t.product == s.product or t.group == "refining" or self.with_crude

    def _large(self, t: Track) -> bool:
        """Whether a region is large enough to count in a story about the whole country."""
        s = self.subject
        if s.region != "US" or t.region in {"US", "CUSHING", *s.felt}:
            return True
        measure, last = "runs" if t.measure == "utilization" else t.measure, slice(self.reader.base - 3, self.reader.base + 1)
        part, whole = (np.nansum(self.reader.values(measure, t.product, r)[0][last]) for r in (t.region, "US"))
        return bool(part >= SMALL_REGION * whole)

    # -- other events of the time ---------------------------------------------
    def touches(self, e: E.Event) -> bool:
        """Whether another event reaches this story: it concerns the product, and it began near here or in the whole country."""
        if not E.concerns(e, self.subject.product) or (self.day is not None and E.known(e, self.day) is None):
            return False
        return e.region == "US" or not self.near.isdisjoint(e.regions if self.day is None else e.regions[:1])

    @cached_property
    def next_shock(self) -> E.Event | None:
        """The next documented shock in the same place. Once it is news, a change may belong to that one instead."""
        s = self.subject
        home, first, last = {s.region, s.area, "US", *self.parts}, f"{s.end if s.move else s.start:%Y-%m-%d}", f"{self.weeks[-1]:%Y-%m-%d}"
        found = [e for e in self.library.events if e.kind == "market" and e.category in SHOCKS and first < e.start <= last and e.region in home and self.touches(e)]
        shock = min(found, key=lambda e: e.start, default=None)
        if shock is None or s.event is None or s.event.category not in LASTING:
            return shock
        return shock if s.end is not None and f"{s.end:%Y-%m-%d}" < shock.start else None        # a shortage or a war that was still on takes the next shock in

    @cached_property
    def background(self) -> list[E.Event]:
        """Market events that began in the year before and were still going on."""
        s, own = self.subject, {e.id for e in self.sources}
        first, day = f"{s.start - pd.DateOffset(years=1):%Y-%m-%d}", f"{s.start:%Y-%m-%d}"
        ended = lambda e: e.end if e.end and (self.day is None or e.end <= self.day) else None                    # an earlier view does not know an end that was still to come
        on = lambda e: end >= day if (end := ended(e)) else e.category in LASTING
        found = [e for e in self.library.events if e.kind == "market" and e.id not in own and first <= e.start < day and on(e) and self.touches(e)]
        return sorted(found, key=lambda e: e.start)[-3:]

    @cached_property
    def also(self) -> list[E.Event]:
        """Other documented events near the story that began during the first 13 weeks, or in the month before."""
        found = self._others(min(self.weeks[-1], self.base + pd.Timedelta(weeks=SETTLE)))
        return sorted(found, key=lambda e: (e.kind == "refinery", e.start))[:8]

    def _others(self, until: pd.Timestamp) -> list[E.Event]:
        """Documented events near the story that began by ``until``, from a month before the start on. A second record of this very event is left out."""
        s, own = self.subject, {e.id for e in self.sources}
        first, last = f"{s.start - pd.Timedelta(days=30):%Y-%m-%d}", f"{until:%Y-%m-%d}"
        twin = lambda e: s.event is not None and (e.id in s.event.related or s.event.id in e.related) and abs((pd.Timestamp(e.start) - s.start).days) <= 1
        return [e for e in self.library.events if e.id not in own and first <= e.start and (e.opens if self.day is None else e.start) <= last and e.category != "sale"
                and self.touches(e) and not twin(e)]

    def crowd(self, day: pd.Timestamp) -> list[E.Event]:
        """Up to three other market events that were news by ``day`` and can also have moved prices, shocks before the rest."""
        rest = [e for e in self._others(day + pd.Timedelta(days=30)) if e.kind == "market" and news_day(e) <= day]
        found = {e.id: e for e in self.background + rest}.values()
        return sorted(sorted(found, key=lambda e: e.category not in SHOCKS)[:3], key=lambda e: e.start)

    def title(self, e: E.Event) -> str:
        """The name of an event, or the plain title that was public in an earlier view."""
        return e.name if self.day is None else e.blind_title

    @property
    def caveats(self) -> list[str]:
        """What the library says about its record of this event. An earlier view has none, because people wrote them later."""
        e = self.subject.event
        return [] if e is None or self.day is not None else sorted(e.caveats, key=lambda text: not _READING.search(text))

    @property
    def warnings(self) -> list[str]:
        """The caveats that change how the figures read: a second storm mixes in, or somebody chose the dates."""
        return [text for text in self.caveats if _READING.search(text)]

    # -- weekly figures -------------------------------------------------------
    @cached_property
    def reader(self) -> Reader:
        back = AP.WEEKLY.history + 5
        return Reader(self.repo, pd.date_range(self.base - pd.Timedelta(weeks=back), self.weeks[-1], freq="7D"), back)

    @cached_property
    def tracks(self) -> dict[str, Track]:
        read = lambda *what: self.reader.track(*what, self.ahead, self.limit)
        out = {t.id: t for what in dict.fromkeys(_wanted(self.subject)) if (t := read(*what)) is not None}
        for r in F.FULL_REGIONS:                                         # EIA's weekly utilization of the regions is too young to judge a storm of 2005 or 2012
            used = out.get(f"utilization.CRUDE.{r}")
            if (used is None or used.path is None) and f"runs.CRUDE.{r}" not in out and (t := read("runs", "CRUDE", r)) is not None:
                out[t.id] = t
        return out

    def track(self, measure: str, region: str, product: str | None = None) -> Track | None:
        return self.tracks.get(f"{measure}.{product or self.subject.product}.{region}")

    def refining(self, region: str) -> Track | None:
        """How hard the refineries of a region ran: utilization, or crude runs where utilization is too young to judge."""
        used = self.track("utilization", region, "CRUDE")
        return used if used is not None and used.path is not None else self.track("runs", region, "CRUDE")

    @cached_property
    def judged(self) -> list[Track]:
        """Every figure with an expected path that is steady enough to judge."""
        return [t for t in self.tracks.values() if t.steady]

    @cached_property
    def off_path(self) -> list[Track]:
        """Every figure that left its path, the first ones first."""
        return sorted((t for t in self.judged if t.abnormal(self.limit)), key=lambda t: (t.path.first, -abs(t.path.factor[t.path.first])))

    @cached_property
    def moved(self) -> list[Track]:
        """The figures that left their path and can belong to the story, the first ones first."""
        return [t for t in self.off_path if self.belongs(t)]

    @property
    def nearby(self) -> list[Track]:
        """The same without the stocks at the other end of the usual route. Those follow a change, so they cannot say what came first."""
        return [t for t in self.moved if t.region in self.near]

    def main(self, t: Track) -> bool:
        """Whether a figure speaks about the place where the story is told."""
        return t.region in {self.subject.region, self.subject.area}

    @cached_property
    def pairs(self) -> list[L.Pair]:
        """Pairs of figures that supply logic connects, tested on the five years before the event."""
        s, held = self.subject, self.track("stocks", self.subject.area)
        if s.product == "CRUDE":
            lines = [(self.track("runs", s.area), held), (self.track("imports", s.area), held), (self.track("stocks", "CUSHING"), self.track("stocks", "P3"))]
        else:
            made = self.track("production", s.area)
            lines = [(self.refining(s.area), made), (made, held)]
            if self.partner:                                             # the sender first
                ends = (s.region, self.partner) if s.region == "P3" else (self.partner, s.region)
                lines.append(tuple(self.track("stocks", r) for r in ends))
        found = [L.pair(x.name, x.known, y.name, y.known) for x, y in lines if x is not None and y is not None and x is not y]
        if self.main_spread is not None and self.home is not None:       # the product's main price difference against the stocks of the region
            weeks = self.reader.index[: self.reader.base + 1]
            weekly = P.weekly(P.daily(self.repo, self.main_spread.id)).reindex(weeks).where(weeks < self.price_start)          # the last week can hold the news already
            found.append(L.pair(self.main_spread.name, weekly.to_numpy(), self.home.name, self.home.known))
        return [x for x in found if x is not None]

    # -- stocks ---------------------------------------------------------------
    @cached_property
    def stocks(self) -> list[Track]:
        """Stocks of the product: the main region first, then the country, then the rest."""
        s = self.subject
        found = [t for t in self.tracks.values() if t.measure == "stocks" and t.product == s.product]
        return sorted(found, key=lambda t: (t.region != s.region, t.region != s.area, t.region != "US"))

    @cached_property
    def home(self) -> Track | None:
        """Stocks in the region where the story is told."""
        return next((t for t in self.stocks if t.region == self.subject.region and t.path is not None), None)

    def norms(self, t: Track) -> pd.DataFrame:
        """A stock line against the same weeks of the five years before: the last week before the event, then every week after it."""
        weeks = pd.DatetimeIndex([self.base, *self.weeks])
        past = self.repo.get(t.key, start=self.base - pd.DateOffset(years=6), end=self.weeks[-1])
        out = usual_before(past, weeks)[["avg", "min", "max"]]
        out["value"] = np.r_[t.last, t.path.actual]
        out["pct"] = 100.0 * (out["value"] / out["avg"] - 1.0)
        return out

    @cached_property
    def extreme(self) -> Extreme | None:
        """The week in which the main stocks stood furthest from the five-year average."""
        if self.home is None:
            return None
        n, path = self.norms(self.home), self.home.path
        pct, stop = n["pct"].to_numpy(), self.limit + 1
        if not np.isfinite(pct[0]) or not np.isfinite(pct[1: stop]).any():
            return None
        down = path.gap[path.worst] < 0 if self.home.abnormal(self.limit) else np.nanmean(pct[1: stop]) < pct[0]
        row = 1 + int(np.nanargmin(pct[1: stop]) if down else np.nanargmax(pct[1: stop]))
        near = pct >= pct[0] if down else pct <= pct[0]
        back = next((n.index[i] for i in range(row + 1, len(pct) - 1) if near[i] and near[i + 1]), None)
        gap, start = (float(n["value"].iloc[i] - n["avg"].iloc[i]) for i in (row, 0))
        share = start / gap if gap * start > 0 and abs(start) < abs(gap) else None
        return Extreme(row, n.index[row], bool(down), float(n["value"].iloc[row]), float(pct[row]), float(pct[0]), share, back, float(pct[np.isfinite(pct)][-1]))

    def shown(self, t: Track) -> np.ndarray:
        """Values for the chart, from half a year before the event."""
        after = t.path.actual if t.path else self.reader.values(t.measure, t.product, t.region)[0][self.reader.base + 1:]
        return np.r_[t.known[-BEFORE - 1:], after]

    def season(self, key: str, week: pd.Timestamp) -> dict | None:
        """One week against the same week of the five years before it. None when EIA has no figure for that week."""
        stats = snapshot(self.repo.get(key, end=week), "W")
        return stats if stats and stats["date"] == f"{week:%Y-%m-%d}" else None

    # -- prices ---------------------------------------------------------------
    @property
    def own_price(self) -> str | None:
        """The price difference that the user picked, when the story is a price move."""
        m = self.subject.move
        return m.measure if m is not None and m.kind == "price" else None

    @cached_property
    def quotes(self) -> list[Quote]:
        """The usual prices of the product, those of the main region, and the one that the user picked."""
        s, until = self.subject, None if self.next_shock is None else news_day(self.next_shock)
        ids = (*((self.own_price,) if self.own_price else ()), *LOCAL_PRICES.get((s.product, s.area), ()), *R.PRICE_SETS.get(s.product, R.OTHER_PRICES))
        return quotes(self.repo, tuple(dict.fromkeys(ids)), s.product, self.price_start, self.ahead, self.price_days, until)

    @cached_property
    def price_days(self) -> int:
        """Trading days after the news in which a price change can belong to the event."""
        s = self.subject
        if self.sudden:
            return SOON
        length = 0 if s.end is None else (s.end - s.start).days * 5 // 7
        return min(5 * MOST, max(SOON if s.move else LATER, length + 10))

    @property
    def price_start(self) -> pd.Timestamp:
        """Prices can move as soon as the news is out."""
        return news_day(self.subject.event) if self.subject.event else self.subject.start

    @property
    def price_mark(self) -> str:
        """What the prices are read from: the news, the start of an event that was not news on that day, or the move."""
        e = self.subject.event
        return "move" if e is None else "news" if e.first_public and pd.Timestamp(e.first_public) == self.price_start else "start"

    def background_price(self, q: Quote) -> bool:
        """Crude alone is background in the story of a fuel."""
        return self.subject.product != "CRUDE" and q.crude_only

    def driver(self, q: Quote) -> P.PriceDef:
        """The market that a price speaks about. In a difference between two places, it is the one whose own price moved more."""
        legs = [q.id] if q.kind == "price" else [leg for leg, _ in P.SPREADS[q.id].legs if P.PRICES[leg].product != "CRUDE"]
        days = [q.after.index[0], q.after.index[q.peak]]
        moved = lambda leg: float(np.nan_to_num(np.abs(np.diff(P.daily(self.repo, leg).reindex(days)))[0]))
        return P.PRICES[max(legs, key=moved)]

    @cached_property
    def price_rank(self) -> dict[str, int]:
        """How much each price says about the story: 0 for a market inside it, 1 for the market next door, 2 for a market elsewhere."""
        return {q.id: self._price_rank(q) for q in self.quotes}

    def _price_rank(self, q: Quote) -> int:
        s = self.subject
        if q.id == self.own_price:
            return 0
        if q.crude_only:                                                 # a world price: the subject of a crude story, and the background of any other
            return 0 if s.product == "CRUDE" else 1 if s.region == "US" else 2
        if q.kind == "retail":                                           # the average of the country follows the Gulf Coast and the East Coast most
            return 0 if s.region == "US" else 1 if s.area in {"P1", "P3"} else 2
        market, own = V.PLACES.get(self.driver(q).place), {s.area, *(_area(r) for r in s.felt)}
        if s.region == "US":
            return 2 if market == "P5" and "P5" not in own else 0        # the West Coast is a market of its own
        if market in own:
            return 0
        return 1 if s.area != "P5" and market in {"P3", _area(self.partner or "P3")} else 2

    @cached_property
    def telling(self) -> list[Quote]:
        """The prices that moved far more than usual and can belong to the story. The one that the user picked comes first, then the nearest market."""
        return sorted((q for q in self.quotes if q.id == self.own_price or (q.big and self.price_rank[q.id] < 2)), key=self._price_order)

    def _price_order(self, q: Quote) -> tuple[bool, int, float]:
        return q.id != self.own_price, self.price_rank[q.id], -(q.times(q.peak) or 0.0)

    @cached_property
    def common_quote(self) -> Quote | None:
        """When no price moved far more than it often does: the one near the story that came closest, if its change looks large."""
        near = [q for q in self.quotes if q.large and q.rare is not None and self.price_rank[q.id] < 2 and q.kind != "retail" and not self.background_price(q)]
        return min(near, key=lambda q: q.rare) if near and not self.telling else None

    @cached_property
    def ranked_quotes(self) -> list[Quote]:
        """Every price: the ones that tell most about the story first, then the rest by how near their market is."""
        return self.telling + sorted((q for q in self.quotes if q not in self.telling), key=self._price_order)

    @property
    def lead_quote(self) -> Quote | None:
        """The market price that tells most about the story, if one moved far more than usual."""
        return next((q for q in self.telling if q.kind != "retail" and not self.background_price(q)), None)

    @property
    def has_market(self) -> bool:
        """Whether EIA publishes a spot price of the product inside the story. It has none for the Midwest or the Rocky Mountains."""
        return any(q.kind != "retail" and self.price_rank[q.id] == 0 for q in self.quotes)

    @cached_property
    def main_spread(self) -> Quote | None:
        """The price difference that speaks about the main region, or else the margin over crude."""
        spreads, usual = [q for q in self.quotes if q.kind == "spread"], "crude" if self.subject.product == "CRUDE" else "crack"
        here = lambda q: q.group == "location" and any(V.PLACES.get(P.PRICES[leg].place) == self.subject.area for leg, _ in P.SPREADS[q.id].legs)
        return next((q for fits in (lambda q: q.id == self.own_price, here, lambda q: q.group == usual) for q in spreads if fits(q)), None)

    # -- monthly figures --------------------------------------------------------
    @cached_property
    def _routes(self) -> tuple[pd.DatetimeIndex, list[Monthly], str | None]:
        try:
            return *routes(self.repo, self.subject.product, self.subject.start, min(12, max(3, self.ahead * 7 // 30)), self.near), None
        except MissingTable as e:
            return pd.DatetimeIndex([]), [], str(e)

    @property
    def months(self) -> pd.DatetimeIndex:
        return self._routes[0]

    @property
    def routes(self) -> list[Monthly]:
        return self._routes[1]

    @property
    def no_routes(self) -> str | None:
        """Why there are no routes at all, when their source was never downloaded."""
        return self._routes[2]

    @cached_property
    def months_open(self) -> int:
        """How many of the months after the event can belong to it."""
        s, day = self.subject, self.weeks[self.limit - 1]
        if self.sudden and s.end is not None:
            day = min(day, s.end + AFTERMATH)
        if self.next_shock is not None:
            day = min(day, pd.Timestamp(self.next_shock.start))
        return max(1, int((self.months <= day + pd.offsets.MonthEnd(0)).sum()))

    @cached_property
    def districts(self) -> list[Monthly]:
        """The refining districts of the main PADD, when the library names one of them or refining there left its path."""
        s = self.subject
        if s.area not in PADDS:
            return []
        named = s.event is not None and self.day is None and any(r in REFINING_DISTRICTS for r in s.event.regions)
        hit = (t := self.refining(s.area)) is not None and t.abnormal(self.limit)
        return districts(self.repo, s.area, s.start, min(3, self.months_open)) if named or hit else []

    @cached_property
    def plant(self) -> Plant | None:
        """The size of the refinery beside its region. None when the story is not about one refinery, or when nobody lists its size."""
        s, e = self.subject, self.subject.event
        if e is None or e.kind != "refinery" or s.area not in PADDS or e.region is None or _area(e.region) != s.area:
            return None
        whole = self.repo.get(f"M.capacity_operable.CRUDE.{s.area}", end=s.start).tail(1)
        if e.capacity_kbd and self.day is None:
            size, said, source = float(e.capacity_kbd), "The event touched {} of crude capacity", None
        elif (listed := self._listed(e)) is not None and len(listed):
            size, first = float(listed["cdu_operable_bcd"].sum()) / 1000.0, listed.iloc[0]
            said = "The whole plant could run {} of crude on " + X.day(first["capacity_date"])
            source = E.Source("eia_capacity", "U.S. Energy Information Administration", "Refinery Capacity Report", CAPACITY_REPORT, f"{first['released']:%Y-%m-%d}", None)
        else:
            return None
        if whole.empty or not size > 0:
            return None
        return Plant(size, 100.0 * size / float(whole.iloc[0]), e.category == "restart", said.format(X.level(size, "kb/d")), source)

    def _listed(self, e: E.Event) -> pd.DataFrame | None:
        """The rows of EIA's yearly refinery list for one event, if that list was public."""
        try:
            table = self.repo.table("refineries")
        except (KeyError, OSError):
            return None
        return table[table["refinery_id"].isin(e.refinery_ids) & (table["released"] <= (pd.Timestamp.max if self.day is None else pd.Timestamp(self.day)))]

    # -- alerts -------------------------------------------------------------
    @property
    def watched(self) -> str | None:
        """The product that BARREL's alerts follow: this one, or the product it is part of."""
        p = self.subject.product
        return p if p in CORE_PRODUCTS else PRODUCTS[p].parent if PRODUCTS[p].parent in CORE_PRODUCTS else None

    def _watches(self, product: str, region: str, measure: str) -> bool:
        """Whether an alert can speak about this story: on the product or on refining, in a place that belongs to it."""
        if region not in self.near and not (region == self.partner and measure in {"stocks", "change_4w"}):
            return False
        return product == self.watched or (product, measure) == ("CRUDE", "utilization")

    @cached_property
    def alert_weeks(self) -> pd.DatetimeIndex:
        """The last report before the event, and those of the 13 weeks after it."""
        return pd.date_range(self.seen, min(self.weeks[-1], self.base + pd.Timedelta(weeks=SETTLE)), freq="7D")

    @cached_property
    def alerts(self) -> AlertRecord | None:
        """Alerts as they stood at each report. None when BARREL's alerts do not cover the product or the time."""
        from . import anomalies as A

        if self.watched is None or self.seen < A.HISTORY_START:
            return None
        w = A.watch(self.whole)
        past = pd.date_range(max(self.seen - pd.Timedelta(weeks=260), A.HISTORY_START), self.seen - pd.Timedelta(weeks=1), freq="7D")
        before, after, counts, out = w.index.get_indexer(past), w.index.get_indexer(self.alert_weeks), np.zeros(len(past)), []
        for (p, r, m), j in w.columns.items():
            if not self._watches(p, r, m):
                continue
            sides = R.alert_sides(w.z[:, j], w.may_open[:, j], np.r_[before, after])
            counts += np.array(sides[: len(before)], dtype=float) != 0
            first = next((i for i, side in enumerate(sides[len(before):]) if side), None)
            if first is not None:
                key = F.stock_key("CRUDE", "CUSHING") if r == "CUSHING" else F.series_keys(p, r).get(m)
                out.append(Alert(m, p, r, sides[len(before) + first], first, key))
        return AlertRecord(sorted(out, key=lambda a: a.first), float(counts.mean()) if len(counts) else 0.0, counts)

    # -- sources ------------------------------------------------------------
    @cached_property
    def sources(self) -> list[E.Event]:
        """The event itself. For a move, the documented events of the same weeks, which may have nothing to do with it."""
        return [self.subject.event] if self.subject.event else V.alongside(self.library, self.subject.move, self.day)[:3]

    @cached_property
    def facts(self) -> dict[str, list[tuple[E.Event, E.Fact]]]:
        """Dated statements by step. A fact from the months before the event belongs to the first step."""
        out: dict[str, list[tuple[E.Event, E.Fact]]] = {}
        first, last = (self.subject.start - pd.Timedelta(days=d) for d in (7 * BEFORE, 3))
        for e in self.sources:
            for f in e.facts if self.day is None else E.known(e, self.day).facts:
                out.setdefault("before" if first <= pd.Timestamp(f.date) < last else topic(f.statement), []).append((e, f))
        return out

    @cached_property
    def claims(self) -> dict[str, list[tuple[E.Event, E.Claim]]]:
        """Statements that name a cause, by step. An earlier view has none, because all of them came later."""
        out: dict[str, list[tuple[E.Event, E.Claim]]] = {}
        for e in self.sources if self.day is None else ():
            for c in e.causes:
                out.setdefault(topic(c.statement), []).append((e, c))
        return out
