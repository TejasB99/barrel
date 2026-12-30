"""Can this blend be delivered to this place on this day? The answer is yes, no or unknown.

Each check belongs to one layer, federal or state, and names its rule. The answer is "no" if one check fails, and
"unknown" if none fails but one cannot be decided. Pipeline and terminal grades are a separate matter: see
``specs_lanes.py``. They never change the legal answer.

A pressure before ethanol and a pressure after ethanol are two different numbers. If the user gives one, the other is
a range, because ethanol does not add the same to every base. If the limit lies inside the range, the answer is
"unknown": only a test can tell. One case is an exception. Where operators publish a base pressure for an area, such as
7.8 psi for upstate New York, a base at or below it counts as fit for that limit.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from math import inf

from .specs_book import ONE_DAY, Book, Window, day_text, month_day, on_year
from .specs_engine import BASE, CLASS_A, E10, E15, MAY_TO_SEPTEMBER, Day, Limit, Limits, Place, Ruling, on_day, turning_days
from .specs_text import capital, explain, limits_text, number, short, window_text

YES, NO, UNKNOWN = "yes", "no", "unknown"
#: Two pressures count as equal within this distance, in psi. It only absorbs rounding inside the computer.
TINY = 1e-6
#: The rules for sulfur and for ethanol blends that this module reads start in this year.
TIER_3 = 2017
#: Bases above this pressure are winter gasoline, for which ethanol adds less. No public limit lies between 10.0 and 10.5 psi.
SUMMER_BASE = 10.0


@dataclass(frozen=True)
class Kind:
    """A type of gasoline as traders name it."""

    id: str
    name: str
    family: str                     # conventional, reformulated, california or arizona
    base: bool                      # a base becomes gasoline when somebody adds ethanol
    after_ethanol: bool             # how the trade states its pressure
    about: str


KINDS: dict[str, Kind] = {k.id: k for k in (
    Kind("CBOB", "CBOB", "conventional", True, False, "Base for conventional gasoline. Its pressure is stated before ethanol."),
    Kind("RBOB", "RBOB", "reformulated", True, True, "Base for reformulated gasoline. Its pressure is tested after ethanol goes in."),
    Kind("CONVENTIONAL", "Conventional gasoline", "conventional", False, True, "Finished gasoline for areas outside the reformulated programme."),
    Kind("RFG", "Reformulated gasoline (RFG)", "reformulated", False, True, "Finished gasoline for reformulated areas."),
    Kind("CARBOB", "CARBOB", "california", True, False, "Base for California gasoline. Its pressure is stated before ethanol."),
    Kind("CALIFORNIA", "California gasoline", "california", False, True, "Finished gasoline that meets California's recipe."),
    Kind("AZRBOB", "AZRBOB", "arizona", True, False, "Base for the Phoenix area. Its pressure is stated before ethanol."),
    Kind("ARIZONA", "Arizona cleaner burning gasoline", "arizona", False, True, "Finished gasoline that meets the recipe for the Phoenix area."),
)}
OCTANES = {"REGULAR": "Regular", "MIDGRADE": "Midgrade", "PREMIUM": "Premium"}


@dataclass(frozen=True)
class Blend:
    kind: str
    rvp: float | None = None
    after_ethanol: bool | None = None           # None: as the trade states it for this type
    ethanol: float = 10.0                       # percent by volume in the finished gasoline
    octane: str = "REGULAR"
    sulfur: float | None = None                 # ppm

    @property
    def band(self) -> int:
        """Which of the three limits counts."""
        return BASE if self.ethanol < 9.0 else E10 if self.ethanol <= 10.0 else E15


@dataclass(frozen=True)
class Check:
    id: str                         # type, pressure, class, ethanol, oxygen or sulfur
    layer: str                      # federal or state
    answer: str
    text: str
    program_id: str | None = None
    source_ids: tuple[str, ...] = ()


Range = tuple[float, float]


@dataclass(frozen=True)
class Pressure:
    """The lowest and highest pressure that fit what the user gave, before and after ethanol."""

    before: Range
    after: Range
    certified: bool = False         # the user gave none, so this is the most that the type may have


def validate(blend: Blend) -> None:
    if blend.kind not in KINDS:
        raise ValueError(f"Unknown gasoline type: {blend.kind}. Choose from {', '.join(KINDS)}.")
    if blend.octane not in OCTANES:
        raise ValueError(f"Unknown grade: {blend.octane}. Choose from {', '.join(OCTANES)}.")
    if blend.rvp is not None and not 0 < blend.rvp <= 20:
        raise ValueError("The vapor pressure must be above 0 and at most 20 psi.")
    if not 0 <= blend.ethanol <= 85:
        raise ValueError("Ethanol must be between 0 and 85 percent.")
    if blend.sulfur is not None and not 0 <= blend.sulfur <= 1000:
        raise ValueError("Sulfur must be between 0 and 1,000 ppm.")


def worst(answers) -> str:
    found = set(answers)
    return NO if NO in found else UNKNOWN if UNKNOWN in found else YES


# ---------------------------------------------------------------------------
# Pressure before and after ethanol
# ---------------------------------------------------------------------------
def boost(book: Book, neat: float) -> dict:
    """What 10% ethanol adds, as the file assumes it. It adds more to a summer base than to a winter base."""
    wanted = "ETHANOL_BOOST_SUMMER" if neat <= SUMMER_BASE else "ETHANOL_BOOST_WINTER"
    return next(a for a in book.raw["assumptions"] if a["id"] == wanted)


def add_ethanol(book: Book, neat: float, ethanol: float) -> Range:
    """The range after ethanol. The file has the effect of 10% ethanol only, so other shares of 9% and more use it too."""
    add = boost(book, neat)
    return (neat, neat) if ethanol == 0 else (neat + (add["low"] if ethanol >= 9.0 else 0.0), neat + add["high"])


def take_ethanol(book: Book, finished: float, ethanol: float) -> Range:
    """The range before ethanol that fits a pressure after it."""
    add = boost(book, finished - 1.0)
    return (finished, finished) if ethanol == 0 else (finished - add["high"], finished - (add["low"] if ethanol >= 9.0 else 0.0))


def published_base(book: Book, top: float) -> dict | None:
    """The highest base pressure that operators or a state publish for a limit after ethanol. EPA's round figure for RBOB is no such promise."""
    fit = [p for p in book.raw["pools"] if p["neat_basis"] != "EPA estimate" and p["finished_rvp_max_psi_e10"] <= top + TINY]
    return max(fit, key=lambda p: (p["neat_rvp_max_psi"], p["finished_rvp_max_psi_e10"]), default=None)


def pressure(book: Book, blend: Blend, d: date) -> Pressure | None:
    """What is known about the pressure. Without a number from the user, some types still have a ceiling that they are certified to."""
    kind = KINDS[blend.kind]
    if blend.rvp is not None:
        if kind.after_ethanol if blend.after_ethanol is None else blend.after_ethanol:
            return Pressure(take_ethanol(book, blend.rvp, blend.ethanol), (blend.rvp, blend.rvp))
        return Pressure((blend.rvp, blend.rvp), add_ethanol(book, blend.rvp, blend.ethanol))
    pool = {"reformulated": "RBOB_74", "california": "CARBOB_599", "arizona": "AZRBOB_57"}.get(kind.family)
    season = Window(601, 930) if kind.family == "arizona" else MAY_TO_SEPTEMBER
    relaxed = any(w.start <= d <= w.end and w.effect != "E15_GETS_E10_LIMIT" and any(p.startswith(("RFG", "AZ", "CARB")) for p in w.lifts) for w in book.waivers)
    if pool is None or relaxed or not season.holds(d):                          # under a waiver the same type may carry a higher pressure
        return None
    top = next(p for p in book.raw["pools"] if p["id"] == pool)
    return Pressure((0.0, top["neat_rvp_max_psi"]), (0.0, top["finished_rvp_max_psi_e10"]), certified=True)


def judge(value: Range, limit: Limit) -> str:
    low, high = value
    return YES if high <= limit.safe + TINY else NO if low > limit.barred + TINY else UNKNOWN


def range_text(value: Range) -> str:
    low, high = value
    return f"{number(low)} psi" if high - low < 0.05 else f"at most {number(high)} psi" if low == 0 else f"{number(low)} to {number(high)} psi"


def _pressure_text(blend: Blend, value: Pressure) -> str:
    kind = KINDS[blend.kind]
    if value.certified:
        return f"{kind.name} is certified at {number(value.after[1])} psi or less after ethanol in this season."
    if blend.ethanol == 0:
        return f"This blend has {range_text(value.after)}."
    if value.after[0] == value.after[1]:
        return f"This blend has {range_text(value.after)} with {blend.ethanol:g}% ethanol."
    return f"{range_text(value.before)} before ethanol comes to {range_text(value.after)} with {blend.ethanol:g}% ethanol."


def _allowed(book: Book, blend: Blend, r: Ruling, d: date) -> str:
    """What one rule allows for this share of ethanol, as a sentence."""
    top, name = r.limits[blend.band], capital(short(book, r.program))
    if top.psi is None:
        return explain(book, r, d, None) + (f" A blend at or below {number(top.safe)} psi is legal in any case." if top.safe > 0 and r.open_point != "base_only" else "")
    most = f"{number(top.psi)} psi{('', ' with 9 to 10% ethanol', ' with 10 to 15% ethanol')[blend.band]}"
    aside = r.action == "lifted" or (r.open_point in ("base_only", "no_number") and top != r.written[blend.band])
    return f"{name} is set aside on this date, so {most} is allowed." if aside else f"{name} allows {most}."


def _meets(book: Book, blend: Blend, value: Pressure, limit: Limit) -> tuple[str, str, tuple[str, ...]]:
    """Does the blend meet a limit? With a sentence about its pressure, and the sources of that sentence. A published base counts as fit where the range leaves it open."""
    answer = judge(value.after, limit)
    published = published_base(book, limit.safe) if answer == UNKNOWN and blend.band != BASE else None
    if published and value.before[1] <= published["neat_rvp_max_psi"] + TINY:
        text = (f"The published base for {number(limit.safe)} psi after ethanol is {number(published['neat_rvp_max_psi'])} psi before it, and this one has {range_text(value.before)}. "
                "Test the blend: ethanol can add more than 1.0 psi.")
        return YES, text, tuple(published["source_ids"])
    return answer, _pressure_text(blend, value), ()


def _pressure_checks(book: Book, blend: Blend, day: Day, d: date, value: Pressure | None) -> list[Check]:
    """One check for each rule with a pressure limit, and one for each state rule that keeps extra pressure from 10 to 15% ethanol."""
    if not day.rulings:
        return []
    if blend.ethanol > 15.0:
        return [Check("pressure", "federal", UNKNOWN, "The limits here cover blends of up to 15% ethanol. Flex fuel has rules of its own, which BARREL does not have.",
                      day.governing.program.id, day.governing.program.source_ids)]
    found = []
    for r in day.rulings:
        base, top, allowed = r.limits[BASE], r.limits[blend.band], _allowed(book, blend, r, d)
        sources = tuple(dict.fromkeys((*r.program.source_ids, *(s for w in r.waivers for s in w.source_ids), *(r.answer.source_ids if r.answer else ()))))
        if value is None:
            found.append(Check("pressure", r.program.layer, UNKNOWN, f"{allowed} Give the vapor pressure to check it.", r.program.id, sources))
            continue
        if r.open_point == "base_only" and blend.band != BASE:                  # the letter counts before ethanol, so the base decides
            answer = judge(value.before, base)
            text = f"{allowed} This base has {range_text(value.before)}.{' Only a test can tell.' if answer == UNKNOWN else ''}"
            found.append(Check("pressure", r.program.layer, answer, text, r.program.id, sources))
            continue
        answer, about, more = _meets(book, blend, value, top)
        text, sources = f"{allowed} {about}", tuple(dict.fromkeys((*sources, *more)))
        if top.safe > base.safe and blend.band != BASE:                         # the extra room for ethanol counts only if the base meets the lower limit
            before = judge(value.before, base)
            if worst((answer, before)) != answer:
                text = f"{capital(short(book, r.program))} allows the extra pressure only if the base meets {number(base.safe)} psi before ethanol. This base has {range_text(value.before)}."
            answer = worst((answer, before))
        if answer == UNKNOWN and top.psi is not None:
            text += " Only a test can tell."
        found.append(Check("pressure", r.program.layer, answer, text, r.program.id, sources))
    if blend.band == E15 and value is not None:
        limit = day.limits[E15]
        for p in day.e15_by:
            answer, about, more = _meets(book, blend, value, limit)
            state = book.state_name(p.id[:2])
            if limit.psi is not None:
                room = f"{state}'s own rule gives extra pressure to 9 to 10% ethanol only, so this blend must meet {number(limit.psi)} psi."
            else:
                room = f"{book.caution(p, d) or f'What {state} allows for 10 to 15% ethanol is not known.'} A blend at or below {number(limit.safe)} psi is legal in any case."
            found.append(Check("pressure", "state", answer, f"{room} {about}", p.id, tuple(dict.fromkeys((*p.source_ids, *more)))))
    return found


# ---------------------------------------------------------------------------
# Outside the summer season: the state's own class
# ---------------------------------------------------------------------------
def winter_table(book: Book, state: str) -> dict | None:
    return next((s for s in book.raw["winter"]["state_schedules"] if s["state"] == state and s["steps"]), None)


#: Does the state's own table give 10 to 15% ethanol the extra pressure? The file says so in e15.state_rules, in words. Georgia's change is not confirmed.
#: A state that is not here counts as not known.
TABLE_E15 = {"MD": True, "SD": True, "IA": True, "AL": False, "GA": None}
#: Most changes in Maryland's table have an overlap of 15 days.
OVERLAP_DAYS = {"MD": 15}
#: The first day of each table as the researchers read it. The sources name these days. What the states had before is not in the file.
TABLE_SINCE = {"MD": date(2025, 3, 3), "GA": date(2020, 3, 22), "AL": date(2008, 3, 26), "SD": date(2024, 11, 11), "IA": date(2025, 2, 12)}


def state_class(book: Book, state: str, d: date, level: str) -> tuple[Limits, dict | None]:
    """The limits of the state's fuel quality rule outside the federal season, and the table they come from.

    Most states adopt ASTM D4814, whose table by state and month is not public. Its lowest class outside summer is A: 9.0 psi.
    """
    table = winter_table(book, state)
    steps = [(Window(month_day(s["start_mmdd"]), month_day(s["end_mmdd"])), s) for s in table["steps"]] if table else []
    now = next((s for w, s in steps if w.holds(d)), None) if d >= TABLE_SINCE.get(state, d) else None
    if now is None:
        return tuple(Limit(None, x, inf) for x in CLASS_A), None
    base, e10 = Limit.at(now["rvp_max_psi"]), Limit.at(now["rvp_max_psi_e10"])
    opens = on_year(d.year, month_day(now["start_mmdd"]))
    selling_off = level == "retail" and d.month == 5 or 0 <= (d - opens).days < OVERLAP_DAYS.get(state, 0)
    if selling_off:                                                             # what arrived before the change may still be sold
        before = next((s for w, s in steps if w.holds(opens - ONE_DAY)), now)
        base = Limit(None, min(base.safe, before["rvp_max_psi"]), max(base.barred, before["rvp_max_psi"]))
        e10 = Limit(None, min(e10.safe, before["rvp_max_psi_e10"]), max(e10.barred, before["rvp_max_psi_e10"]))
    e15 = {True: e10, False: base, None: Limit(None, base.safe, e10.barred)}[TABLE_E15.get(state)]
    return (base, e10, e15), table


def _class_check(book: Book, blend: Blend, state: str, day: Day, d: date, level: str, value: Pressure | None) -> list[Check]:
    if any(r.program.id == "FED_90" or r.program.kind == "AZ_CBG" for r in day.rulings) or blend.ethanol > 15.0:
        return []
    limits, table = state_class(book, state, d, level)
    top, name, month = limits[blend.band], book.state_name(state), f"{d:%B}"
    sources = tuple(table["source_ids"]) if table else tuple(book.raw["winter"]["source_ids"])
    closed = f"The table of {name} that BARREL has starts on {day_text(TABLE_SINCE[state])}, so its class for this date is not known." if d < TABLE_SINCE.get(state, d) else None
    if value is None:
        text = f"{name}'s own table gives {limits_text(limits)}." if table else closed or f"{name}'s pressure class for {month} is not public."
        return [Check("class", "state", UNKNOWN, f"{text} Give the vapor pressure to check it.", None, sources)]
    answer = judge(value.after, top)
    if answer == UNKNOWN and blend.band == E10 and value.before[1] <= limits[BASE].safe + TINY:
        whose = f"{name}'s own table for {month}" if table else f"every class that a state can use in {month}. The lowest one"
        text = f"The base has {range_text(value.before)} before ethanol. That fits {whose}{', which' if table else ''} allows {number(limits[BASE].safe)} psi before ethanol."
        return [Check("class", "state", YES, text, None, sources)]
    if table:
        text = f"{name}'s own table for {month}: {limits_text(limits)}. {_pressure_text(blend, value)}"
    elif answer == YES:
        text = f"{_pressure_text(blend, value)} That fits every class that a state can use in {month}."
    else:
        text = f"{closed or f"No federal limit applies, but {name}'s own pressure class for {month} is not public."} {_pressure_text(blend, value)}"
    return [Check("class", "state", answer, text, None, sources)]


# ---------------------------------------------------------------------------
# Type
# ---------------------------------------------------------------------------
MOVES = ("ECFR_1090_1010",)


def _type_checks(book: Book, blend: Blend, state: str, place: Place, day: Day, d: date, value: Pressure | None) -> list[Check]:
    """Does the area take this type at all?"""
    kind, swaps = KINDS[blend.kind], d >= winter_swap(book)
    if state == "CA":
        ok = kind.family == "california"
        rule = next((c.program_id for c in place.covers if book.programs[c.program_id].kind == "CARB"), None)
        return [Check("type", "state", YES if ok else NO, f"California takes only gasoline made to its own recipe, all year. {kind.name} {'meets' if ok else 'does not meet'} it.",
                      rule, ("CA_2262", "CA_2266_5"))]
    found = []
    phoenix = next((r for r in day.rulings if r.program.kind == "AZ_CBG"), None)
    if phoenix:
        relaxed = phoenix.action == "lifted" and all(w.effect != "REGIONAL_RVP_RELIEF" for w in phoenix.waivers)
        sources = tuple(dict.fromkeys((*phoenix.program.source_ids, *(s for w in phoenix.waivers for s in w.source_ids))))
        if kind.family == "arizona":
            answer, text = YES, f"{kind.name} is made for the Phoenix area."
        elif relaxed:
            answer, text = YES, "Arizona and EPA have set the Phoenix recipe aside for now, so ordinary gasoline may be sold there."
        elif phoenix.action in ("lifted", "unknown") and phoenix.open_point != "lead":
            answer, text = UNKNOWN, "EPA relaxed the Phoenix rule on this date. BARREL does not know if ordinary gasoline could enter."
        elif kind.family == "conventional":
            answer, text = NO, f"Phoenix takes only gasoline certified to Arizona's own recipe. {kind.name} is not."
        else:
            answer, text = UNKNOWN, f"Phoenix takes only gasoline certified to Arizona's own recipe. {kind.name} may pass it, but the supplier has to certify the batch."
        found.append(Check("type", "state", answer, text, phoenix.program.id, sources))
    rfg = next((r for r in day.rulings if r.program.kind == "RFG"), None)
    if rfg:
        found.append(_reformulated(kind, rfg, value))
    elif not swaps and kind.family != "reformulated" and (programme := next((c.program_id for c in place.covers if c.on(d) and book.programs[c.program_id].kind == "RFG"), None)):
        # A view of the past must not hear of the rule that came later.
        text = "This area takes reformulated gasoline in summer. BARREL does not have the rule that said which gasoline could enter for the rest of the year."
        found.append(Check("type", "federal", UNKNOWN, text, programme, (*book.programs[programme].source_ids, *MOVES)))
    if not found:
        text = {"conventional": f"{kind.name} may enter: this area does not need reformulated gasoline on this date.",
                "reformulated": f"{kind.name} may enter. It can go to any area with a looser limit{', and in winter it swaps freely with conventional gasoline' if swaps else ''}.",
                "california": f"{kind.name} may leave California only if the seller certifies it again, or renames it as reformulated or conventional gasoline.",
                "arizona": f"{kind.name} may enter an area with a looser limit."}[kind.family]
        found.append(Check("type", "federal", YES, text, None, ("ECFR_1090_625", *MOVES) if kind.family == "california" else MOVES))
    return found


def winter_swap(book: Book) -> date:
    """Since this day reformulated and ordinary gasoline differ in summer only. The file reads the rules in force since then."""
    return date.fromisoformat(book.raw["federal"]["reformulated_gasoline"]["rvp_cap_since"])


def _reformulated(kind: Kind, rfg: Ruling, value: Pressure | None) -> Check:
    """An area with reformulated gasoline takes another type only if a test shows 7.4 psi or less and the seller renames it."""
    sources = tuple(dict.fromkeys((*rfg.program.source_ids, *(s for w in rfg.waivers for s in w.source_ids), *MOVES)))
    check = lambda answer, text: Check("type", "federal", answer, text, rfg.program.id, sources)                 # noqa: E731
    if kind.family == "reformulated":
        return check(YES, f"This area takes reformulated gasoline, so {kind.name} may enter.")
    if rfg.waivers:                                                             # each letter that names the programme lets other gasoline in, with or without a number for it
        return check(YES, "A waiver by EPA lets ordinary gasoline into this area for now.")
    rule = "This area takes reformulated gasoline in this season."
    if rfg.open_point == "emissions":                                           # EPA turned that limit into 7.4 psi later, so a higher pressure would have failed it too
        early = value is not None and not value.certified and judge(value.after, Limit.at(rfg.program.e10)) != NO
        return check(UNKNOWN if early else NO, f"{rule} It had to meet a limit on emissions then. "
                     + (f"A pressure alone does not show if {kind.name} could." if early else f"{kind.name} may enter only if the seller certifies it against that limit."))
    if value is None or value.certified:
        return check(NO, f"{rule} {kind.name} may enter only if a test shows 7.4 psi or less after ethanol and the seller renames it.")
    tested = judge(value.after, Limit.at(rfg.program.e10))
    return check(tested, {YES: f"{rule} At this pressure the seller may rename {kind.name} as RFG or RBOB, once a test confirms 7.4 psi or less.",
                          NO: f"{rule} {kind.name} above 7.4 psi may not enter.",
                          UNKNOWN: f"{rule} {kind.name} may enter only if a test shows 7.4 psi or less after ethanol."}[tested])


# ---------------------------------------------------------------------------
# Ethanol, oxygen and sulfur
# ---------------------------------------------------------------------------
#: Oxygen by weight in a blend, for each percent of ethanol by volume. The file gives 3.1 to 3.7 for 10% ethanol.
OXYGEN = (0.31, 0.37)
#: States that ask for 10% ethanol count a blend from this share up. The file says so for Minnesota and Oregon.
COUNTS_AS_TEN = 9.2
#: Is premium free of a state's ethanol rule? In Minnesota only some of it is.
PREMIUM_FREE = {"MN": UNKNOWN, "MO": YES, "OR": YES}


def _ethanol_checks(book: Book, blend: Blend, state: str, day: Day) -> list[Check]:
    found = []
    lifted = {r.program.id for r in day.rulings if r.action == "lifted"}
    for n in day.needs:
        p = book.programs[n.program_id]
        season = f"from {window_text(n.window)}"
        if n.kind == "ethanol":
            if p.id in lifted:
                found.append(Check("ethanol", "state", YES, f"The {n.minimum:g}% ethanol rule for Phoenix is set aside for now, so a blend with less may be sold.", p.id, p.source_ids))
                continue
            instead = f" Another way is {n.instead}." if n.instead else ""
            answer = YES if blend.ethanol >= n.minimum - TINY else NO
            found.append(Check("ethanol", "state", answer, f"Phoenix gasoline must hold at least {n.minimum:g}% ethanol {season}. "
                                                           f"This blend holds {blend.ethanol:g}%.{instead if answer == NO else ''}", p.id, p.source_ids))
        else:
            low, high = (x * blend.ethanol for x in OXYGEN)
            answer = YES if low >= n.minimum - TINY else NO if high < n.minimum - TINY else UNKNOWN
            held = f"holds {low:.1f} to {high:.1f}%" if blend.ethanol else "holds none"
            found.append(Check("oxygen", "state", answer, f"{p.name} needs {n.minimum:g}% oxygen by weight {season}. This blend {held}.", p.id, tuple(p.source_ids)))
    mandate = next((r for r in book.raw["state_ethanol_rules"] if r["state"] == state and r["in_force"] and r["min_ethanol_vol_pct"]), None)
    if mandate and blend.ethanol < COUNTS_AS_TEN:
        exempt = PREMIUM_FREE.get(state, UNKNOWN) if blend.octane == "PREMIUM" else UNKNOWN if state == "MO" else NO
        found.append(Check("ethanol", "state", exempt, f"{book.state_name(state)}: {mandate['rule']} This blend holds {blend.ethanol:g}%. Exempt: {mandate['exemptions']}", None,
                           tuple(mandate["source_ids"])))
    if state == "CA" and blend.ethanol > book.raw["california_phase_3"]["ethanol_max_vol_pct"]:
        found.append(Check("ethanol", "state", UNKNOWN, f"California's recipe stops at 10% ethanol. {book.raw['california_phase_3']['e15']}", None,
                           tuple(book.raw["california_phase_3"]["source_ids"])))
    return found


def _sulfur_checks(book: Book, blend: Blend, state: str, day: Day, d: date, level: str) -> list[Check]:
    if blend.sulfur is None:
        return []
    if d.year < TIER_3:
        return [Check("sulfur", "federal", UNKNOWN, f"BARREL has the sulfur limits from {TIER_3} on only.", None, ("ECFR_1090_205",))]
    rule, value = book.raw["federal"]["sulfur"], f"This blend has {blend.sulfur:g} ppm."
    cap = rule["refinery_gate_cap_ppm"] if level == "refinery" else rule["downstream_cap_ppm"]
    found = [Check("sulfur", "federal", YES if blend.sulfur <= cap else NO,
                   f"The federal cap is {cap:g} ppm {'at the refinery gate' if level == 'refinery' else 'after the refinery'}. {value}", None, tuple(rule["source_ids"]))]
    if state == "CA":
        base = next(b for b in book.raw["blendstocks"] if b["id"] == "CARBOB")["limits"]["sulfur_max_ppm"]
        cap = base if KINDS[blend.kind].base else next(x["cap_high"] for x in book.raw["california_phase_3"]["limits"] if x["property"] == "Sulfur")
        found.append(Check("sulfur", "state", YES if blend.sulfur <= cap else NO, f"California's cap is {cap:g} ppm. {value}", None, ("CA_2262", "CA_2266_5")))
    phoenix = next((r for r in day.rulings if r.program.kind == "AZ_CBG"), None)
    if phoenix and phoenix.action != "lifted" and Window(1101, 331).holds(d):
        cap = book.raw["arizona_recipes"]["type_2"]["sulfur_max_ppm"]
        text = f"The winter recipe for Phoenix has {cap:g} ppm, or another recipe that passes the state's model. {value}"
        found.append(Check("sulfur", "state", YES if blend.sulfur <= cap else UNKNOWN, text, phoenix.program.id, tuple(book.raw["arizona_recipes"]["source_ids"])))
    return found


# ---------------------------------------------------------------------------
# All checks for one place and day
# ---------------------------------------------------------------------------
def legal_checks(book: Book, blend: Blend, state: str, place: Place, d: date, level: str) -> list[Check]:
    """Every federal and state check. The ones that decide come first, and of those the ones of the governing rule."""
    day, value = on_day(book, place, d, level), pressure(book, blend, d)
    if day.exempt:
        text = f"The federal summer limits do not reach {book.state_name(state)}. BARREL has not researched the state's own fuel rules."
        found = [Check("pressure", "state", UNKNOWN, text, None, tuple(book.raw["federal"]["exemptions"][0]["source_ids"])), *_sulfur_checks(book, blend, state, day, d, level)]
    else:
        found = [*_type_checks(book, blend, state, place, day, d, value), *_pressure_checks(book, blend, day, d, value), *_class_check(book, blend, state, day, d, level, value),
                 *_ethanol_checks(book, blend, state, day), *_sulfur_checks(book, blend, state, day, d, level)]
    governing = day.governing and day.governing.program.id
    return sorted(found, key=lambda c: ((NO, UNKNOWN, YES).index(c.answer), c.program_id != governing))


def verdict(book: Book, blend: Blend, state: str, place: Place, d: date, level: str) -> tuple[str, Check]:
    """The answer, and the check that decides it. If nothing fails, that is the one that says how much pressure is allowed."""
    checks = legal_checks(book, blend, state, place, d, level)
    answer = checks[0].answer
    return answer, checks[0] if answer != YES else next((c for c in checks if c.id in ("pressure", "class")), checks[0])


def joint(book: Book, blend: Blend, state: str, places: tuple[Place, ...], d: date, level: str) -> tuple[str, Check]:
    """The answer for a county with more than one set of rules. It is clear only if every set gives the same one."""
    found = [verdict(book, blend, state, p, d, level) for p in places]
    if len({answer for answer, _ in found}) == 1:
        return found[0]
    words = {YES: "yes", NO: "no", UNKNOWN: "not known"}
    return UNKNOWN, Check("area", "state", UNKNOWN, "This county lies in two areas with different rules. "
                                                    f"The answer is {' in one part and '.join(words[a] for a, _ in found)} in the other, so check the address.")


@dataclass(frozen=True)
class Spell:
    """Days in a row with the same answer."""

    start: date
    end: date
    answer: str
    check: Check


def spells(book: Book, blend: Blend, state: str, places: dict[int, tuple[Place, ...]], start: date, end: date, level: str) -> list[Spell]:
    """The answer for every day between two dates. ``places`` holds the sets of rules of each year."""
    days = {start}
    for year, sets in places.items():
        days |= {x for place in sets for x in turning_days(book, place, year) if start < x <= end}
        for s in (winter_table(book, state) or {"steps": []})["steps"]:
            opens = on_year(year, month_day(s["start_mmdd"]))
            days |= {x for x in (opens, date.fromordinal(opens.toordinal() + OVERLAP_DAYS.get(state, 0))) if start < x <= end}
    days |= {x for x in (TABLE_SINCE.get(state, start), winter_swap(book)) if start < x <= end}
    found: list[Spell] = []
    ordered = sorted(days)
    for first, after in zip(ordered, [*ordered[1:], end + ONE_DAY]):
        answer, check = joint(book, blend, state, places[first.year], first, level)
        if found and found[-1].answer == answer:
            found[-1] = Spell(found[-1].start, after - ONE_DAY, answer, found[-1].check)
        else:
            found.append(Spell(first, after - ONE_DAY, answer, check))
    return found


# ---------------------------------------------------------------------------
# What would help
# ---------------------------------------------------------------------------
def highest_base(book: Book, limits: Limits, ethanol: float) -> float | None:
    """The highest pressure before ethanol that passes without a test, for a blend with this much ethanol."""
    top = limits[BASE if ethanol < 9.0 else E10 if ethanol <= 10.0 else E15].safe
    if top == -inf:
        return None
    if ethanol == 0:
        return top
    published = published_base(book, top) if ethanol >= 9.0 and top <= SUMMER_BASE else None
    return min(limits[BASE].safe, max(round(top - boost(book, top - 1.0)["high"], 2), published["neat_rvp_max_psi"] if published else 0.0))


def fixes(book: Book, blend: Blend, state: str, place: Place, d: date, level: str, checks: list[Check], ahead: list[Spell]) -> list[str]:
    """What would turn the answer into a yes."""
    if worst(c.answer for c in checks) == YES:
        return []
    found, failed = [], {c.id for c in checks if c.answer != YES}
    day = on_day(book, place, d, level)
    if "type" in failed:
        wanted = "CARBOB" if state == "CA" else "AZRBOB" if any(r.program.kind == "AZ_CBG" for r in day.rulings) else "RBOB"
        found.append(f"Ship {wanted} instead.")
    before = day.governing and day.governing.open_point == "base_only"          # a letter that counts before ethanol: its number is the answer
    if "pressure" in failed and day.limits and (most := day.limits[BASE].safe if before else highest_base(book, day.limits, blend.ethanol)):
        found.append(f"A base at or below {number(most)} psi before ethanol passes with {blend.ethanol:g}% ethanol." if blend.ethanol else
                     f"A pressure at or below {number(most)} psi passes.")
    if "ethanol" in failed and blend.ethanol < 9.0:
        found.append("Blend 10% ethanol.")
    later = next((s for s in ahead if s.answer == YES), None)
    if later:
        found.append(f"This blend is legal from {day_text(later.start)} to {day_text(later.end)}.")
    return found
