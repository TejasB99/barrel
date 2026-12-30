"""Which pressure limit holds in a place, on a day, at one point in the chain.

The rules of the game, from the reference file:

* The federal 9.0 psi limit applies in every county of the lower 48 states. Other rules come on top. The strictest one in season wins.
* A federal waiver lifts federal enforcement only. A state rule stands until the state acts, and where nobody
  could find out what the state did, the limit is unknown.
* 10 to 15% ethanol gets the extra pressure of a 10% blend only if every rule in season allows it.

A limit that is not known still says something. If Maine either kept 9.0 psi or followed EPA to 10.0, then a blend
at 9.0 is legal and one at 10.5 is not. :class:`Limit` carries both ends, so a check answers "unknown" only
between them.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from math import inf

from .specs_book import ONE_DAY, Answer, Book, Cover, Need, Program, Triple, Waiver, Window, on_year

BASE, E10, E15 = 0, 1, 2
#: The federal season. It stands in for the season of a rule whose own dates were not found.
MAY_TO_SEPTEMBER = Window(501, 915)
#: Class A of ASTM D4814, the lowest one outside summer. When EPA let winter gasoline in early, each limit moved to a class at least this high.
CLASS_A: Triple = (9.0, 10.0, 9.0)


@dataclass(frozen=True)
class Limit:
    """The highest legal pressure in psi, or ``None`` if it is not known."""

    psi: float | None
    safe: float                     # a blend at or below this is legal, whatever the open point turns out to be
    barred: float                   # a blend above this is illegal in any case

    @staticmethod
    def at(psi: float) -> Limit:
        return Limit(psi, psi, psi)

    def lifted(self, to: float | None, ceiling: float = inf) -> Limit:
        """A waiver never tightens a limit. A new limit without a number is not known, but it can have a ceiling."""
        if to is None:
            return Limit(None, self.safe, max(self.barred, ceiling))
        return Limit(None if self.psi is None else max(self.psi, to), max(self.safe, to), max(self.barred, to))

    def doubtful(self, up_to: float | None) -> Limit:
        """The limit stands, or it went up. Nobody could find out which."""
        return Limit(None, self.safe, inf if up_to is None else max(self.barred, up_to))


Limits = tuple[Limit, Limit, Limit]
NOTHING = Limit(None, -inf, inf)


def strictest(a: Limit, b: Limit) -> Limit:
    return Limit(None if a.psi is None or b.psi is None else min(a.psi, b.psi), min(a.safe, b.safe), min(a.barred, b.barred))


@dataclass(frozen=True)
class Ruling:
    """What one rule asks for on one day. ``written`` is the limit before any waiver."""

    program: Program
    limits: Limits
    written: Limits
    action: str                     # applies, lifted, kept or unknown
    open_point: str | None = None   # why it is unknown: lead, dates, emissions, no_statement, state_unknown, no_number, or base_only (the letter has a number before ethanol only)
    waivers: tuple[Waiver, ...] = ()
    answer: Answer | None = None


@dataclass(frozen=True)
class Day:
    """Every rule that counts in one place on one day, and what they add up to."""

    exempt: bool
    limits: Limits | None           # None: no rule sets a pressure limit on this day
    rulings: tuple[Ruling, ...] = ()
    governing: Ruling | None = None
    e15_by: tuple[Program, ...] = ()        # state rules that keep the extra pressure from 10 to 15% ethanol, or may do so
    needs: tuple[Need, ...] = ()

    @property
    def signature(self) -> tuple:
        """Two days with the same signature look the same on a calendar."""
        g = self.governing
        return self.limits, g and (g.program.id, g.action, g.open_point), tuple(p.id for p in self.e15_by), tuple(n.program_id for n in self.needs)


@dataclass(frozen=True, eq=False)
class Place:
    """What counts for a county: the rules over it and the waivers that reach it. Many counties share one.

    Get one from :func:`place_of` or :func:`make_place`. They return the same object for the same rules, so two places can be compared quickly.
    """

    exempt: bool
    covers: tuple[Cover, ...]
    waivers: tuple[Waiver, ...]


@dataclass(frozen=True)
class Stretch:
    """Days in a row on which nothing changes. Both ends count."""

    start: date
    end: date
    day: Day


def month_before(d: date) -> date:
    last = d.replace(day=1) - ONE_DAY
    return last.replace(day=min(d.day, last.day))


# ---------------------------------------------------------------------------
# One rule
# ---------------------------------------------------------------------------
def _limits(book: Book, p: Program, values: Triple, d: date) -> Limits:
    """Turn a rule's numbers into limits. The file leaves the third number out where the ethanol rule settles it."""
    base, e10, e15 = values
    first = Limit.at(base)
    second = Limit(None, base, inf) if e10 is None else Limit.at(e10)
    if e15 is not None:
        third = Limit.at(e15)
    elif p.e15_rule == "UNKNOWN":
        third = Limit(None, base, second.barred)
    else:
        third = second if p.e15_rule == "FEDERAL_ALLOWANCE" and book.e15_allowed(d) else first
    return first, second, third


def _step(p: Program, d: date, station: bool) -> Triple | None:
    """The limit in a rule with several steps in the year. A step at the pump binds the terminal too: it supplies the pump."""
    places = ("all", "pump") if station else ("all", "terminal", "pump")
    return next((s.limits for s in p.steps if s.at in places and s.window.holds(d)), None)


def tighter_soon(p: Program, d: date) -> tuple[date, Triple] | None:
    """The day within a month on which stations must meet a tighter limit, where the rule gives no date for terminals.

    Terminals have to change before stations do, on a day that the rule leaves open. One month is the lead that
    the federal rule gives them.
    """
    if not p.steps:
        season = p.seasons[2]
        opens = on_year(d.year, season.start) if season and not p.seasons[1] else None
        return (opens, (p.base, p.e10, None)) if opens and month_before(opens) <= d < opens else None
    now = _step(p, d, station=False)
    for s in p.steps:
        opens = next(x for x in (on_year(d.year, s.window.start), on_year(d.year + 1, s.window.start)) if x > d)
        if s.at == "pump" and month_before(opens) <= d and now and (s.limits[BASE], s.limits[E10]) < (now[BASE], now[E10]):
            return opens, s.limits
    return None


def _in_past(book: Book, p: Program, d: date) -> tuple[float | None, float | None] | None:
    """The base and 10% limits in an earlier year. ``None``: the rule had no pressure limit then, or none that anybody wrote down.

    A view of the past does not know a limit that nobody had announced yet, so it goes on with the one before it.
    """
    for h in reversed(p.history):
        if h.start <= d and book.file.change_known(p, h.start, book.known):
            return None if h.psi is None else (h.psi, None if p.e10 is None else round(p.e10 - p.base + h.psi, 2))
    return p.base, p.e10


def written(book: Book, p: Program, d: date, level: str) -> tuple[Limits, str | None] | None:
    """The limit in the text of one rule, and the reason if it is not known. ``None`` out of season."""
    refinery = p.seasons[0]
    if level == "refinery" and refinery and p.maker is not None:
        if not refinery.holds(d):
            return None
        flat, dry = p.maker, book.raw["california_phase_3"]["limits"][0]["flat_without_ethanol"]
        return (Limit(dry, dry, p.base), Limit(flat, flat, p.e10), Limit(flat, flat, p.base)), None
    if p.steps:
        now = _step(p, d, level == "retail")
        if now is None:
            return None
        limits, soon = _limits(book, p, now, d), None if level == "retail" else tighter_soon(p, d)
        if soon is None:
            return limits, None
        later = _limits(book, p, soon[1], d)
        return tuple(Limit(None, b.safe, a.barred) for a, b in zip(limits, later)), "lead"
    past = _in_past(book, p, d)
    season = p.season(level)
    if season is None:                                                          # the notices that ended the rule do not give its season
        return (tuple(Limit(None, x.safe, inf) for x in _limits(book, p, (*past, None), d)), "dates") if MAY_TO_SEPTEMBER.holds(d) else None
    if not season.holds(d):
        if level == "retail" or not tighter_soon(p, d):
            return None
        return tuple(Limit(None, x.safe, inf) for x in _limits(book, p, (*past, None), d)), "lead"
    return ((NOTHING,) * 3, "emissions") if past is None else (_limits(book, p, (*past, None), d), None)


def _new_limits(w: Waiver, p: Program, limits: Limits) -> Triple:
    """What a waiver raises a rule to. EPA's waivers for 15% ethanol promise it the limit of 10%, whatever that is on the day."""
    base, e10, e15 = w.lifts[p.id]
    return (base, e10, max(e15, limits[E10].safe)) if w.effect == "E15_GETS_E10_LIMIT" else (base, e10, e15)


def rule(book: Book, p: Program, d: date, level: str, waivers: tuple[Waiver, ...]) -> Ruling | None:
    """One rule on one day, after EPA's waivers and the state's own answer to them."""
    found = written(book, p, d, level)
    if found is None:
        return None
    limits, open_point = found
    covering = tuple(w for w in waivers if p.id in w.lifts)
    lifts = [_new_limits(w, p, limits) for w in covering]
    best = tuple(None if any(x[i] is None for x in lifts) else max((x[i] for x in lifts), default=None) for i in range(3))
    said = book.answer(p.id, d) if p.layer == "state" else None

    def lifted(to: Triple, ceilings: tuple[float, ...] = (inf,) * 3) -> Ruling:
        gap = open_point if open_point != "emissions" else None                 # a letter that sets the rule aside answers this one
        after = tuple(a.lifted(x, c) for a, x, c in zip(limits, to, ceilings))
        if to[BASE] is None and any(w.winter for w in covering):
            after = tuple(Limit(x.psi, max(x.safe, least), max(x.barred, least)) for x, least in zip(after, CLASS_A))
        elif to[BASE] is not None:
            if open_point == "emissions":                                       # there was no pressure limit before, so the number in the letter is the limit
                after = tuple(x if number is None else Limit.at(number) for x, number in zip(after, to))
            after = tuple(x if x.psi is not None else Limit(None, max(x.safe, to[BASE]), x.barred) for x in after)               # ethanol adds pressure: at this number the base has less
        if gap is None:                                                         # both ends in one place: the number is known after all
            after = tuple(Limit.at(x.safe) if x.safe == x.barred else x for x in after)
        if gap is None and any(x.psi is None for x in after[:2]):
            gap = "base_only" if after[BASE].psi is not None and all(w.before_ethanol(d) for w in covering) else "no_number"
        # EPA's summer waivers for 15% ethanol leave the first two limits where they were: the rule still applies.
        return Ruling(p, after, limits, "unknown" if gap else "applies" if after[:2] == limits[:2] else "lifted", gap, covering, said)

    if p.layer == "federal" or (said and said.response == "FOLLOWS_BY_RULE"):
        if covering:
            return lifted(best)
    elif said and said.response == "LIFTED":
        if p.in_federal_plan is False:
            return lifted(said.limits)
        if covering:                                                            # EPA can still enforce the rule, so both have to let go: the lower number counts
            both = tuple(None if a is None or b is None else min(a, b) for a, b in zip(best, said.limits))
            return lifted(both, tuple(min((x for x in pair if x is not None), default=inf) for pair in zip(best, said.limits)))
    elif (said and said.response == "UNKNOWN") or (said is None and covering):
        after = tuple(a.doubtful(x if covering else None) for a, x in zip(limits, best))
        return Ruling(p, after, limits, "unknown", "state_unknown" if said else "no_statement", covering, said)
    action = "unknown" if open_point else "kept" if said and said.response == "KEPT" and covering else "applies"
    return Ruling(p, limits, limits, action, open_point, covering, said)


def _ruling(book: Book, p: Program, d: date, level: str, waivers: tuple[Waiver, ...], names: tuple[str, ...]) -> Ruling | None:
    """The same rule holds in hundreds of counties, so each answer is kept."""
    key = ("ruling", p.id, d, level, names)
    if key not in book.cache:
        book.cache[key] = rule(book, p, d, level, waivers)
    return book.cache[key]


# ---------------------------------------------------------------------------
# All rules of a place
# ---------------------------------------------------------------------------
def _e15_doubt(book: Book, p: Program, d: date, level: str, waivers: tuple[Waiver, ...], here: set[str]) -> str | None:
    """What a state rule without a pressure limit says about 10 to 15% ethanol: ``base``, ``unknown`` or nothing."""
    season = p.season(level)
    if not p.e15_rule or season is None or not season.holds(d):
        return None
    raising = [w for w in waivers if not here.isdisjoint(w.lifts)]
    said = book.answer(p.id, d)
    response = said.response if said else None
    if raising and response in ("LIFTED", "FOLLOWS_BY_RULE"):
        return None
    if raising and response != "KEPT" and not all(p.id in w.left_out for w in raising):
        return "unknown"
    return "unknown" if p.e15_rule == "UNKNOWN" else "base"


def programs_on(book: Book, place: Place, d: date) -> list[Program]:
    """The rules that exist in a place on a day, in season or not. Each comes once, although a county can have two rows for one rule."""
    return [book.programs[i] for i in dict.fromkeys(["FED_90", *(c.program_id for c in place.covers if c.on(d))])]


def on_day(book: Book, place: Place, d: date, level: str) -> Day:
    """Everything that holds in a place on a day."""
    if place.exempt:
        return Day(True, None)
    programs = programs_on(book, place, d)
    waivers = tuple(w for w in place.waivers if w.on(d, level))
    needs = tuple(n for p in programs for n in p.needs if n.window.holds(d))
    names = tuple(w.id for w in waivers)
    rulings = tuple(r for p in programs if p.sets_limit and (r := _ruling(book, p, d, level, waivers, names)))
    if not rulings:
        return Day(False, None, needs=needs)
    limits = rulings[0].limits
    for r in rulings[1:]:
        limits = tuple(strictest(a, b) for a, b in zip(limits, r.limits))
    if {r.open_point for r in rulings} <= {None, "lead", "no_number", "base_only"}:          # the open point may make no difference. Where a state said nothing, the file wants "unknown"
        limits = tuple(Limit.at(x.safe) if x.safe == x.barred else x for x in limits)
    ids = {p.id for p in programs}
    doubts = {p: x for p in programs if not p.sets_limit and (x := _e15_doubt(book, p, d, level, waivers, ids))}
    base, e10, e15 = limits
    if "base" in doubts.values():
        e15 = strictest(e15, base)
    elif doubts and (e15.psi is None or base.psi is None or e15.psi > base.psi):
        e15 = Limit(None, min(base.safe, e15.safe), e15.barred)
    blame = () if e15 == limits[E15] else tuple(p for p, x in doubts.items() if x == "base" or "base" not in doubts.values())
    return Day(False, (base, e10, e15), rulings, _governing(rulings, limits), blame, needs)


def _governing(rulings: tuple[Ruling, ...], limits: Limits) -> Ruling:
    """The rule to show for a place: the strictest one, or the one that may bind hardest where the limit is not known.

    If two are equal, it is the one that is stricter as written. A waiver can lift Chicago's rule to the ordinary limit, and then the reader has to see the waiver.
    If they are equal there too, it is the federal one: Maryland repeats the limit for reformulated gasoline a month later, and the area is known by the federal rule.
    """
    settled = [r for r in rulings if r.limits[BASE].psi is not None and r.limits[E10].psi is not None]
    if limits[BASE].psi is None or limits[E10].psi is None:
        settled = [r for r in rulings if r not in settled]
    return min(settled or rulings, key=lambda r: (*(x[i].safe for x in (r.limits, r.written) for i in (E10, BASE)), r.program.layer != "federal"))


def turning_days(book: Book, place: Place, year: int) -> list[date]:
    """Every day of a year on which something could change in a place. Between two of them nothing can."""
    programs = {book.default, *(book.programs[c.program_id] for c in place.covers if c.in_year(year))}
    ids = {p.id for p in programs}
    days = {date(year, 1, 1)}
    for w in {MAY_TO_SEPTEMBER, *(w for p in programs for w in (*filter(None, p.seasons), *(s.window for s in p.steps), *(n.window for n in p.needs)))}:
        for y in (year, year + 1):
            opens, shut = w.turns(y)
            days |= {opens, shut, month_before(opens)}
    until = [(c.start, c.end) for c in place.covers] + [(h.start, h.end) for p in programs for h in p.history]         # the last date is outside
    through = [(w.start, w.end) for w in place.waivers] + [(a.start, a.end) for a in book.answers if ids & set(a.program_ids)] + list(book.allowance)
    days |= {d for pair in until for d in pair if d} | {a for a, _ in through} | {b + ONE_DAY for _, b in through if b}
    return sorted(d for d in days if d.year == year)


def stretches(book: Book, place: Place, year: int, level: str) -> tuple[Stretch, ...]:
    """A whole year at one level, cut where something changes."""
    key = ("stretches", place, year, level)
    if key not in book.cache:
        found: list[Stretch] = []
        days = turning_days(book, place, year)
        for first, after in zip(days, [*days[1:], date(year + 1, 1, 1)]):
            day, last = on_day(book, place, first, level), after - ONE_DAY
            if found and found[-1].day.signature == day.signature:
                found[-1] = Stretch(found[-1].start, last, found[-1].day)
            else:
                found.append(Stretch(first, last, day))
        book.cache[key] = tuple(found)
    return book.cache[key]


@dataclass(frozen=True)
class Period:
    """The days around a date with the same limits, across the turn of the year, and the first day with other limits.

    Only the limits without ethanol and with 10% count. The rules for 10 to 15% ethanol change on dates of their own.
    """

    start: date | None              # None: a year back or more
    end: date | None                # None: a year ahead or more
    after: Day | None


def period(book: Book, fips: str, d: date, level: str) -> Period:
    """How long the limits of a county have held and will hold. It looks into the year before and the year after only if it has to."""
    of = lambda year: stretches(book, place_of(book, fips, year), year, level)                  # noqa: E731
    look = lambda s: s.day.limits and s.day.limits[:E15]                                        # noqa: E731
    days = of(d.year)
    now = look(next(s for s in days if s.start <= d <= s.end))
    before = next((s for s in reversed(days) if s.end < d and look(s) != now), None) or next((s for s in reversed(of(d.year - 1)) if look(s) != now), None)
    after = next((s for s in days if s.start > d and look(s) != now), None) or next((s for s in of(d.year + 1) if look(s) != now), None)
    return Period(before and before.end + ONE_DAY, after and after.start - ONE_DAY, after and after.day)


def make_place(book: Book, exempt: bool, covers: tuple[Cover, ...], waivers: tuple[Waiver, ...]) -> Place:
    key = ("place", exempt, tuple(map(id, covers)), tuple(w.id for w in waivers))
    if key not in book.cache:
        book.cache[key] = Place(exempt, covers, waivers)
    return book.cache[key]


def place_of(book: Book, fips: str, year: int | None = None, partial: bool = True) -> Place:
    """The rules of one county. Leave out ``partial`` rules to see the part of the county that they do not reach."""
    state = book.counties[fips].state
    key = ("waivers", state, year)
    if key not in book.cache:
        book.cache[key] = tuple(w for w in book.waivers if state in w.states and (year is None or w.start.year <= year <= w.end.year))
    covers = tuple(c for c in book.covers[fips] if (partial or not c.partial) and (year is None or c.in_year(year)))
    return make_place(book, state in book.exempt, covers, tuple(w for w in book.cache[key] if not w.counties or fips in w.counties))


__all__ = ["BASE", "CLASS_A", "Day", "E10", "E15", "Limit", "Limits", "MAY_TO_SEPTEMBER", "Period", "Place", "Ruling", "Stretch", "make_place", "month_before", "on_day",
           "period", "place_of", "programs_on", "rule", "strictest", "stretches", "tighter_soon", "turning_days", "written"]
