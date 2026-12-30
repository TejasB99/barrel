"""What pipelines publish about the gasoline they take. This is commercial practice, not law.

It never changes the legal answer in ``specs_check.py``. It says whether a blend fits a grade that an operator
publishes for a date. For Wolverine, Badger and Olympic the reference file has no grades. Their answer is "unknown".
It is never worked out from the law, or from what another pipeline does.

The documents have limits of their own:

* A schedule that names a year counts for that year. The others count from the date of the document.
* Most dates count where the barrel enters the pipeline. It reaches the area later.
* Some documents name a grade and no dates. Such a grade counts for the federal season only.
* An operator can change its grades while a waiver runs. A schedule that is older than the waiver cannot show that.
"""

from __future__ import annotations

import re
from calendar import monthrange
from dataclasses import dataclass, replace
from datetime import date, timedelta

from .specs_areas import Area
from .specs_book import ONE_DAY, Book, day_text, month_day, on_year
from .specs_check import KINDS, NO, TINY, UNKNOWN, YES, Blend, Pressure, add_ethanol, judge, pressure, range_text
from .specs_engine import MAY_TO_SEPTEMBER, Day, Limit
from .specs_text import listed, number

RFG = frozenset({"RFG_MANDATORY", "RFG_SEVERE", "RFG_OPTIN"})
CHICAGO, DETROIT, EAST_TEXAS, EL_PASO = (frozenset({x}) for x in ("RFG_MANDATORY", "MI_SE_70", "TX_EAST_78", "TX_ELPASO_70"))
PHOENIX, LAS_VEGAS, FEDERAL_78, SOUTH_CALIFORNIA = (frozenset({x}) for x in ("AZ_CBG", "NV_CLARK_WINTER_RVP", "FED_78", "CARB_A"))
MIDWEST = frozenset({"MIDWEST_NO_ALLOWANCE"})

#: The states that each system crosses on EIA's map of product pipelines. Its own document adds Wyoming and Arizona to ONEOK.
#: Kinder Morgan's line to Phoenix starts in El Paso and crosses New Mexico, but its document names no place in those two states.
#: Badger is not on that map, and the file does not say where it runs.
CROSSES = {
    "BUCKEYE": "CT IA IL IN MA ME MI MO NJ NY OH PA", "COLONIAL": "AL GA LA MD MS NC NJ PA SC TN TX VA", "EXPLORER": "IL IN MO OK TX",
    "ONEOK": "AZ CO IA IL KS MN MO ND NE OK SD TX WI WY", "KINDER_MORGAN_PACIFIC": "AZ CA NV OR", "PRODUCTS_SE": "AL GA LA MS NC SC TN VA",
    "ENERGY_TRANSFER": "MI NJ NY OH PA TX", "WOLVERINE": "IL IN MI", "WEST_SHORE": "IL IN WI", "OLYMPIC": "OR WA",
}
#: How a sentence names an operator. The names in the file list every company behind it.
OPERATORS = {"BUCKEYE": "Buckeye", "COLONIAL": "Colonial", "EXPLORER": "Explorer", "ONEOK": "ONEOK", "KINDER_MORGAN_PACIFIC": "Kinder Morgan (Pacific)",
             "PRODUCTS_SE": "Products (SE)", "ENERGY_TRANSFER": "Energy Transfer", "WOLVERINE": "Wolverine", "WEST_SHORE": "West Shore", "OLYMPIC": "Olympic", "BADGER": "Badger"}
#: Buckeye's calendars list the first and last cycle of each line for this year. A cycle takes five days, and no winter grade is delivered before 16 September.
LINE_YEAR, CYCLE = 2027, timedelta(days=4)
NO_DATES = "BARREL has no dates for this grade, so it counts it for the federal season only."
WHERE = {"origin": "The date counts where the barrel enters the pipeline.", "tank": "The limit applies to terminal tanks.", "destination": "The date counts at the destination."}
NOT_MATCHED = "The operator publishes its grades, but BARREL has not matched this document to areas yet. Read the source."


@dataclass(frozen=True)
class Lane:
    """One line of a pipeline document, and the areas that it speaks about."""

    pipeline: str
    product: str                                # CBOB, RBOB, CARBOB or AZRBOB
    states: str
    place: str | None                           # the schedule's own title. None: the document has the grade, but no dates
    codes: str | None = None                    # None: look the grade up by its pressure
    only: frozenset[str] = frozenset()          # one of these rules covers the area
    never: frozenset[str] = frozenset()         # none of these rules covers the area
    most: float | None = None                   # a limit with 10% ethanol that the document gives for this area only
    line: str | None = None                     # one line of Buckeye's calendars, which has dates of its own

    @property
    def name(self) -> str:
        """The place, without the grade and the year behind it."""
        return self.line or re.sub(r"(, (V\d*S?|VRM|NR|CBOB|RBOB|AZ6 and AZ9))?(, 20\d\d)?$", "", self.place or "")

    @property
    def year(self) -> int | None:
        if self.line:
            return LINE_YEAR
        found = re.search(r", (20\d\d)$", self.place or "")
        return int(found[1]) if found else None

    def reaches(self, area: Area) -> bool:
        rules = {c.program_id for c in area.place.covers}
        return area.state in self.states.split() and (not self.only or not rules.isdisjoint(self.only)) and rules.isdisjoint(self.never)


#: Two of Buckeye's schedules sum up lines that the file also has one by one. The lines are more exact: Maine keeps the lower spring limit a month longer than New York.
SUMMARIES = {"Upstate New York and the Maine products line, 2027", "Long Island, Connecticut and Massachusetts lines, 2027"}
#: Lines that no lane needs: one brings New York's grade through Pennsylvania, and the other has the dates of the Laurel line.
OTHER_LINES = {("Eastern Products, Pennsylvania", "327/328"), ("Lima and Toledo to Pennsylvania (415L and 316L)", "307/308")}
#: Our reading of which schedule serves which area. The titles are the file's own, and a test checks that none is left out.
LANES = (
    Lane("BUCKEYE", "CBOB", "NY", None, "327/328", never=RFG, line="Eastern Products, New York"),
    Lane("BUCKEYE", "CBOB", "ME", None, "327/328", never=RFG, line="Maine"),
    Lane("BUCKEYE", "RBOB", "NY", None, "532/535", only=RFG, line="Long Island"),
    Lane("BUCKEYE", "RBOB", "CT MA", None, "532/535", only=RFG, line="Jet Lines, Connecticut and Massachusetts"),
    Lane("BUCKEYE", "RBOB", "PA", None, "532/535", only=RFG, line="Paulsboro to Malvern"),
    *(Lane("BUCKEYE", "CBOB", "PA", None, "307/308", never=RFG, line=line) for line in ("Laurel", "Eastern Products, Pennsylvania")),
    *(Lane("BUCKEYE", "CBOB", "OH", None, "307/308", line=line) for line in ("Lima and Toledo to Ohio (415 and 316L)", "Lima and Toledo to Columbus, Huntington and Clermont")),
    Lane("BUCKEYE", "CBOB", "MI", None, "307/308", never=DETROIT, line="Lima and Toledo to Michigan"),
    Lane("BUCKEYE", "CBOB", "MI", None, "337/338", only=DETROIT, line="Lima and Toledo to the Detroit area"),
    Lane("BUCKEYE", "CBOB", "IN IL", "Pennsylvania (Laurel) and the Midwest, 2027", "307/308", never=RFG),
    Lane("BUCKEYE", "RBOB", "NJ IN IL", None, "532/535", only=RFG),
    Lane("COLONIAL", "CBOB", "AL GA MD MS NC NJ PA SC TN VA", None, "A2/D2", never=RFG),               # it loads in Texas and Louisiana, and delivers along the way north
    Lane("COLONIAL", "RBOB", "MD NJ PA VA", None, "F1/H1", only=RFG),
    Lane("WEST_SHORE", "CBOB", "IL IN WI", None, "007/008", never=RFG),
    Lane("WEST_SHORE", "RBOB", "IL IN WI", None, "435/432", only=CHICAGO),                             # the same rule covers Milwaukee
    Lane("EXPLORER", "CBOB", "TX", "Houston and Dallas, CBOB, 2026", never=RFG | EAST_TEXAS | EL_PASO | FEDERAL_78),
    Lane("EXPLORER", "CBOB", "TX", None, "30/40", only=EAST_TEXAS),
    Lane("EXPLORER", "RBOB", "TX", "Houston and Dallas, RBOB, 2026", only=RFG),
    Lane("EXPLORER", "CBOB", "MO IL", "St. Louis, CBOB, 2026", never=RFG),
    Lane("EXPLORER", "RBOB", "MO IL", "St. Louis, RBOB, 2026", only=RFG - CHICAGO),
    Lane("EXPLORER", "CBOB", "IN IL", "Hammond and Griffith, CBOB, 2026", never=RFG),
    Lane("EXPLORER", "RBOB", "IN IL", "Hammond and Griffith, RBOB, 2026", only=CHICAGO),
    Lane("ONEOK", "CBOB", "TX", "Texas, V", "V", never=RFG | EAST_TEXAS | EL_PASO | FEDERAL_78),
    *(Lane("ONEOK", "CBOB", "KS OK MN IA MO IL NE WI SD ND", f"{origin}, V", "V", never=RFG) for origin in ("Texas", "Oklahoma", "Kansas", "Illinois", "Minnesota and North Dakota")),
    Lane("ONEOK", "CBOB", "IL IA MN MO NE SD WI", "Five northern and central origins, V78", "V78", only=MIDWEST),
    Lane("ONEOK", "CBOB", "TX", "Texas, V66", "V66", only=EAST_TEXAS),
    Lane("ONEOK", "CBOB", "TX", "El Paso, V3S", "V3S", only=EL_PASO),
    Lane("ONEOK", "RBOB", "TX MO IL WI", "Oklahoma, NR", "NR", only=RFG),
    Lane("ONEOK", "RBOB", "TX MO IL WI", "Texas, NR", "NR", only=RFG),
    Lane("ONEOK", "RBOB", "CO", "Mountain origins, VRM", "VRM", only=RFG),
    Lane("ONEOK", "CBOB", "CO WY", "Mountain origins, V1", "V1", never=RFG),
    Lane("ONEOK", "AZRBOB", "AZ", "Texas (Odessa and Gulf), AZ6 and AZ9, 2026", only=PHOENIX),
    Lane("KINDER_MORGAN_PACIFIC", "CARBOB", "CA", "Northern California terminals", never=SOUTH_CALIFORNIA),
    Lane("KINDER_MORGAN_PACIFIC", "CARBOB", "CA", "Southern California terminals", only=SOUTH_CALIFORNIA),
    Lane("KINDER_MORGAN_PACIFIC", "AZRBOB", "AZ", "Phoenix, Area A", only=PHOENIX),
    Lane("KINDER_MORGAN_PACIFIC", "CBOB", "AZ", "Phoenix outside Area A, and Tucson", never=PHOENIX),
    Lane("KINDER_MORGAN_PACIFIC", "CBOB", "NV", "Las Vegas", only=LAS_VEGAS),
    Lane("KINDER_MORGAN_PACIFIC", "CBOB", "NV", "Reno", only=FEDERAL_78),
    Lane("KINDER_MORGAN_PACIFIC", "CBOB", "OR", "Portland", only=FEDERAL_78),
    Lane("KINDER_MORGAN_PACIFIC", "CBOB", "OR", "Eugene", never=FEDERAL_78),
    Lane("PRODUCTS_SE", "CBOB", CROSSES["PRODUCTS_SE"], None, "L2/U2", never=RFG),
    Lane("PRODUCTS_SE", "RBOB", "VA", None, "F1/H1", only=RFG),
    Lane("ENERGY_TRANSFER", "CBOB", "NY", "New York", never=RFG),
    Lane("ENERGY_TRANSFER", "CBOB", "PA", "Pennsylvania", never=RFG),
    Lane("ENERGY_TRANSFER", "RBOB", "PA NJ", None, "87RB74", only=RFG),
    Lane("ENERGY_TRANSFER", "CBOB", "OH", "Ohio"),
    Lane("ENERGY_TRANSFER", "CBOB", "MI", "Michigan outside Detroit", never=DETROIT),
    Lane("ENERGY_TRANSFER", "CBOB", "MI", "Detroit area", only=DETROIT),
    Lane("ENERGY_TRANSFER", "CBOB", "TX", "Texas, Hebert system", only=EAST_TEXAS),
    Lane("ENERGY_TRANSFER", "CBOB", "TX", None, "87CB90", only=FEDERAL_78, most=8.8),
)


@dataclass(frozen=True)
class Leg:
    """Days in a row with one published limit. Both ends count."""

    start: date
    end: date
    psi: float
    neat: bool                          # True: before ethanol. False: with 10% ethanol
    base: float | None                  # the pressure before ethanol that the operator pairs with a limit after it
    codes: str | None
    volatility_class: str | None
    estimated: bool                     # the document counts in cycles, and we turned them into dates


@dataclass(frozen=True)
class Offer:
    """What one pipeline says about a blend for an area on a day."""

    pipeline: dict
    answer: str
    text: str
    lanes: tuple[Lane, ...] = ()
    leg: Leg | None = None              # the limit that decides, if there is one


def crossing(book: Book, state: str) -> list[dict]:
    """The documents of the systems that cross a state, or a note that there is no public one."""
    return [p for p in book.raw["pipeline_specs"] if state in CROSSES.get(p["id"], "").split()]


def _cycle_day(year: int, cycle: int) -> date:
    """The first day of a cycle, estimated: 72 cycles a year, six to a month."""
    month, turn = divmod(cycle - 1, 6)
    return date(year, month + 1, 1 + min(5 * turn, round(turn * monthrange(year, month + 1)[1] / 6)))


def published(book: Book, pipeline: dict) -> date | None:
    """The date of a document, if it was public at this point in time."""
    day = date.fromisoformat(pipeline["document_date"]) if pipeline["document_date"] else None
    return day if day and book.is_public(day) else None


def _document(book: Book, lane: Lane) -> dict:
    return next(p for p in book.raw["pipeline_specs"] if p["id"] == lane.pipeline)


def in_file(document: dict, lane: Lane) -> bool:
    """Does the document still have what a lane names? An edit to the file can rename a schedule. The answer is then "unknown" until the lane follows."""
    if lane.line:
        return _line(document, lane) is not None
    if lane.place is None:
        return any(g["codes"] == lane.codes and g["season"] == "summer" for g in document["grades"])
    return any(s["place"] == lane.place for s in document["schedules"])


def _line(document: dict, lane: Lane) -> dict | None:
    """The dates of one line. The file writes the two codes of a grade in either order."""
    return next((x for x in document.get("line_details") or () if x["line"] == lane.line and set(x["codes"].split("/")) == set(lane.codes.split("/"))), None)


def no_place(document: dict, lane: Lane) -> str | None:
    """A caution where the operator lists a grade and does not say where it goes. The file then marks the area as "our reading", and that is no public specification."""
    ours = any(g["codes"] == lane.codes and "our reading" in (g.get("use") or "") for g in document["grades"])
    return f"{OPERATORS[document['id']]} names no place for grade {lane.codes}. That it serves this area is our reading." if ours else None


def about(document: dict) -> str:
    """The file's notes on a system. They say that BARREL has not matched a document, until somebody tells the file that a lane reads it."""
    read, notes = any(x.pipeline == document["id"] for x in LANES), document["notes"].replace("; see winter.classes", "")            # the name of a field says nothing to a reader
    return " ".join(s for s in re.split(r"(?<=\.) (?=[A-Z])", notes) if not (read and "BARREL has not matched" in s))


def _leg(document: dict, lane: Lane, start: date, end: date, step: dict, estimated: bool) -> Leg:
    psi, neat = step["rvp_max_psi"], step["measured"] == "neat"
    side = "neat_rvp_max_psi" if neat else "rvp_max_psi_e10"
    # Explorer had a grade for the 2026 waivers only. Its pressure alone does not tell it from the grade before them, so it is left out.
    grade = next((g for g in document["grades"] if g["product"] == lane.product and g.get(side) == psi and "waivers" not in (g.get("use") or "")), {})
    return Leg(start, end, psi, neat, None if neat else grade.get("neat_rvp_max_psi"), lane.codes or grade.get("codes"), step["class"], estimated)


def _line_legs(x: dict, lane: Lane, premium: bool) -> list[Leg]:
    """The spring limit and the summer limit of one line. Premium turns before regular on most lines."""
    grade = "premium" if premium else "regular"
    on = lambda key: on_year(LINE_YEAR, month_day(x[key]))                      # noqa: E731
    first, turn, neat = on(f"first_summer_cycle_{grade}"), on("summer_max_from"), x["measured"] == "neat"
    last = min(on(f"last_summer_cycle_{grade}") + CYCLE, on_year(LINE_YEAR, MAY_TO_SEPTEMBER.end))
    leg = lambda start, end, psi: Leg(start, end, psi, neat, None, lane.codes, None, True)                          # noqa: E731
    if x["spring_max_psi"] == x["summer_max_psi"]:
        return [leg(first, last, x["summer_max_psi"])]
    return [leg(first, turn - ONE_DAY, x["spring_max_psi"]), leg(turn, last, x["summer_max_psi"])]


def legs(book: Book, lane: Lane, year: int, premium: bool = False) -> tuple[Leg, ...]:
    """The published limits of a lane, on the days of one year. Empty if the document does not speak about that year."""
    document = _document(book, lane)
    since = published(book, document)
    if since is None or (lane.year or max(year, since.year)) != year:
        return ()
    if lane.line:
        found = _line_legs(_line(document, lane), lane, premium)
    elif lane.place is None:                                                    # a grade without dates: only its summer pressure is clear, and only in the federal season
        grade = next(g for g in document["grades"] if g["codes"] == lane.codes and g["season"] == "summer")
        base = None if lane.most else grade.get("neat_rvp_max_psi")
        first, last = on_year(year, MAY_TO_SEPTEMBER.start), on_year(year, MAY_TO_SEPTEMBER.end)
        if since > first:                                                       # a list that came out in or after a summer counts from the next one
            return ()
        found = [Leg(first, last, base or lane.most or grade["rvp_max_psi_e10"], base is not None, None, lane.codes, None, False)]
    else:
        plan = next(s for s in document["schedules"] if s["place"] == lane.place)
        found = [_leg(document, lane, on_year(year, month_day(s["start_mmdd"])), on_year(year, month_day(s["end_mmdd"])), s, False) for s in plan["steps"]]
        for s in plan["cycles"]:
            after = _cycle_day(year, s["last_cycle"] + 1) if s["last_cycle"] < 72 else date(year + 1, 1, 1)
            found.append(_leg(document, lane, _cycle_day(year, s["first_cycle"]), after - ONE_DAY, s, True))
    return tuple(x if lane.year or x.start >= since else replace(x, start=since) for x in found if lane.year or x.end >= since)


def where(book: Book, lane: Lane) -> str | None:
    """Where the dates of a lane count: origin, tank or destination."""
    return "origin" if lane.line else next((s["applies_at"] for s in _document(book, lane)["schedules"] if s["place"] == lane.place), None)


# ---------------------------------------------------------------------------
# Does a blend fit?
# ---------------------------------------------------------------------------
PRODUCT = {"conventional": "CBOB", "reformulated": "RBOB", "california": "CARBOB", "arizona": "AZRBOB"}


def _with_ten(book: Book, blend: Blend, value: Pressure) -> tuple[float, float]:
    """Pipelines test a base with 10% ethanol, whatever the buyer blends later."""
    if value.certified or blend.ethanol >= 9.0:
        return value.after
    return add_ethanol(book, value.before[0], 10.0)[0], add_ethanol(book, value.before[1], 10.0)[1]


def _fits(book: Book, blend: Blend, value: Pressure, leg: Leg) -> str:
    found = judge(value.before if leg.neat else _with_ten(book, blend, value), Limit.at(leg.psi))
    return YES if found == UNKNOWN and leg.base and value.before[1] <= leg.base + TINY else found


def _limit_text(leg: Leg) -> str:
    about, first = "about " if leg.estimated else "", f"{leg.start.day} {leg.start:%B}" if leg.start.year == leg.end.year else day_text(leg.start)
    limit = f"{number(leg.psi)} psi {'before ethanol' if leg.neat else 'with 10% ethanol'}"
    return f"{f'grade {leg.codes}, which allows' if leg.codes else 'the limit of'} {limit} from {about}{first} to {about}{day_text(leg.end)}"


def _places(names: list[str]) -> str:
    return "; ".join(names) if any(" and " in n for n in names) else listed(names)


def no_dates(book: Book, document: dict, lanes: list[Lane], product: str, d: date) -> str:
    """Why a public document has no limit for this date."""
    if not lanes:
        return f"The document gives no {product} limit for this area."
    years = sorted({x.year for x in lanes if x.year})
    if years and d.year not in years:
        return f"The published dates are for {listed([str(y) for y in years])} only."
    if d < date.fromisoformat(document["document_date"]):
        return f"The document is dated {day_text(date.fromisoformat(document['document_date']))}. BARREL does not have an older one."
    if any(x.year == LINE_YEAR for x in lanes):
        return "BARREL has the dates of the summer grades only."
    if all(x.place is None for x in lanes):
        if MAY_TO_SEPTEMBER.holds(d):
            return f"The document came out on {day_text(date.fromisoformat(document['document_date']))}, during the season. BARREL counts it from the next summer."
        return "The document gives a summer limit without dates. It does not say which winter grade runs on this date."
    return "The document gives no limit for this date."


def offer(book: Book, document: dict, blend: Blend, area: Area, d: date, day: Day, value: Pressure | None) -> Offer:
    """One pipeline's answer. A reason comes with every "unknown"."""
    kind, product = KINDS[blend.kind], PRODUCT[KINDS[blend.kind].family]
    ours = [x for x in LANES if x.pipeline == document["id"]]
    if not ours:
        return Offer(document, UNKNOWN, NOT_MATCHED if document["status"] == "published" else document["notes"].split(". ")[0].rstrip(".") + ".")
    if published(book, document) is None:
        return Offer(document, UNKNOWN, "The document came out after the point in time that you look at.")
    if not kind.base:
        return Offer(document, UNKNOWN, "The document lists base gasoline only, not finished gasoline.")
    cap = document["limits"]["sulfur_max_ppm"]
    if blend.sulfur is not None and cap and blend.sulfur > cap:
        return Offer(document, NO, f"The pipeline takes at most {cap:g} ppm sulfur. This blend has {blend.sulfur:g} ppm.")
    lanes, premium = [x for x in ours if x.product == product and x.reaches(area)], blend.octane == "PREMIUM"
    if not all(in_file(document, x) for x in lanes):
        return Offer(document, UNKNOWN, NOT_MATCHED)
    now = [(x, leg) for x in lanes for leg in legs(book, x, d.year, premium) if leg.start <= d <= leg.end]
    if not now:
        return Offer(document, UNKNOWN, no_dates(book, document, lanes, product, d), tuple(lanes))
    lane, tightest = min(now, key=lambda x: x[1].psi + (1.0 if x[1].neat else 0.0))
    if caution := no_place(document, lane):
        return Offer(document, UNKNOWN, f"{caution} It allows {number(tightest.psi)} psi {'before ethanol' if tightest.neat else 'with 10% ethanol'}.", tuple(lanes), tightest)
    at_place = WHERE.get(where(book, lane) or "", NO_DATES)
    if value is None:
        return Offer(document, UNKNOWN, f"Give the vapor pressure to check it against {_limit_text(tightest)}. {at_place}", tuple(lanes), tightest)
    found = {x: _fits(book, blend, value, leg) for x, leg in now}
    has = f"This blend has {range_text(value.before)} before ethanol." if tightest.neat else f"With 10% ethanol this blend has {range_text(_with_ten(book, blend, value))}."
    waived = [w for r in day.rulings for w in r.waivers if w.issued > date.fromisoformat(document["document_date"])]
    if len(set(found.values())) > 1:
        fits, not_ = [x.name for x, a in found.items() if a == YES], [x.name for x, a in found.items() if a == NO]
        way = "for" if document["id"] == "EXPLORER" else "from"                  # Explorer's schedules name the destination, ONEOK's the origin
        parts = [f"It fits barrels {way} {_places(fits)}." if fits else "", f"It does not fit barrels {way} {_places(not_)}." if not_ else ""]
        return Offer(document, UNKNOWN, " ".join(filter(None, ("The answer depends on the route.", *parts, at_place))), tuple(lanes), tightest)
    answer = next(iter(found.values()))
    if answer == NO and waived:
        return Offer(document, UNKNOWN, f"It does not fit {_limit_text(tightest)}. But the document is older than the waiver, so the operator may take more now.", tuple(lanes), tightest)
    start = {YES: "It fits", NO: "It does not fit", UNKNOWN: "Only a test can tell if it fits"}[answer]
    text = f"{start} {_limit_text(tightest)}. {'' if answer == YES else has + ' '}{at_place}"
    earlier = next((leg for leg in legs(book, lane, d.year, premium) if leg.end + ONE_DAY == tightest.start), None)
    if where(book, lane) == "origin" and earlier and (d - tightest.start).days < 30:
        text += (f" Until {day_text(earlier.end)} the limit was {number(earlier.psi)} psi {'before' if earlier.neat else 'with 10%'} ethanol, "
                 "and barrels that left before then had to meet it.")
    return Offer(document, answer, text, tuple(lanes), tightest)


def offers(book: Book, blend: Blend, area: Area, d: date, day: Day) -> list[Offer]:
    """What each pipeline that crosses the state says, the clear answers first."""
    value = pressure(book, blend, d)
    found = [offer(book, p, blend, area, d, day, value) for p in crossing(book, area.state)]
    return sorted(found, key=lambda o: (YES, NO, UNKNOWN).index(o.answer))


def overall(found: list[Offer]) -> tuple[str, str]:
    """One answer for the commercial layer. One pipeline that takes the blend is enough. A silent one keeps a "no" from being sure."""
    fits, refused = [OPERATORS[o.pipeline["id"]] for o in found if o.answer == YES], [OPERATORS[o.pipeline["id"]] for o in found if o.answer == NO]
    if fits:
        return YES, f"The blend fits a published grade of {listed(fits)}."
    if not found:
        return UNKNOWN, "BARREL knows of no pipeline that publishes grades for this state."
    if len(refused) == len(found):
        return NO, "The blend fits no published grade of the pipelines that cross this state."
    if refused:
        return UNKNOWN, f"The blend does not fit the published limit of {listed(refused)}. The other pipelines that cross the state give no clear answer."
    return UNKNOWN, "No pipeline that crosses this state gives a clear answer for this date."


__all__ = ["CROSSES", "LANES", "NOT_MATCHED", "NO_DATES", "OPERATORS", "OTHER_LINES", "SUMMARIES", "WHERE", "about", "crossing", "in_file", "legs", "no_dates", "no_place", "offers", "overall", "published", "where"]
