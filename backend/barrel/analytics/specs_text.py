"""Plain words for gasoline limits, rules and waivers, and the sources behind them.

Every sentence on the gasoline screen that depends on a rule is written here, so the map, the calendar and the
delivery check never explain the same rule in two ways.
"""

from __future__ import annotations

from datetime import date, timedelta
from math import isfinite

from ..core.taxonomy import DataClass
from .specs_book import SOLD_LATER, Book, Program, Waiver, Window, day_text
from .specs_engine import BASE, E10, E15, Day, Limits, Ruling, place_of, programs_on, tighter_soon

LEVEL_NAMES = {"refinery": "refineries and importers", "terminal": "terminals", "retail": "filling stations"}
#: How a sentence names a rule. The names in the file are titles.
SHORT = {"FED_90": "the federal 9.0 psi limit", "FED_78": "the federal 7.8 psi limit", "MIDWEST_NO_ALLOWANCE": "the federal 9.0 psi limit without extra pressure for ethanol",
         "AZ_CBG": "Arizona's gasoline rule for Phoenix", "NV_CLARK_WINTER_RVP": "the winter pressure cap in Las Vegas"}
SHORT_KIND = {"RFG": "the federal limit for reformulated gasoline", "CARB": "California's gasoline rule"}
#: How long an answer mentions barrels that came in under a waiver. "Until used up" names no day. Tanks turn over in weeks, so we chose two months.
SELLING_OFF = timedelta(days=60)


def number(x: float) -> str:
    """7.4 and 5.99, but 9.0 and not 9."""
    return f"{x:.1f}" if abs(x * 10 - round(x * 10)) < 1e-6 else f"{x:.2f}"


def capital(text: str) -> str:
    return text[:1].upper() + text[1:]


def listed(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def window_text(w: Window) -> str:
    """1 May to 15 September."""
    one = lambda x: f"{'the end of' if x == 229 else x % 100} {date(2000, x // 100, 1):%B}"                      # noqa: E731
    return f"{one(w.start)} to {one(w.end)}"


def percent(x: float) -> str:
    """A share for a sentence. A small one is not nothing, and a large one is not everything."""
    return "less than 1%" if 0 < x < 1 else "more than 99%" if 99 < x < 100 else f"{x:.0f}%"


def short(book: Book, p: Program) -> str:
    return SHORT.get(p.id) or SHORT_KIND.get(p.kind) or f"the {book.state_name(p.id[:2])} state limit"


# ---------------------------------------------------------------------------
# Limits
# ---------------------------------------------------------------------------
def limits_text(limits: Limits | None) -> str:
    if limits is None:
        return "no summer limit"                                                # a state's winter class still counts, so "no limit" would be wrong
    base, e10, _ = limits
    if base.psi is not None and e10.psi is None and e10.safe == base.psi:
        return f"{number(base.psi)} psi without ethanol, and no number for a blend"
    if base.psi is not None and e10.psi is not None:
        return f"{number(base.psi)} psi, with or without ethanol" if base.psi == e10.psi else f"{number(base.psi)} psi, or {number(e10.psi)} psi with 10% ethanol"
    if not isfinite(base.safe) or not isfinite(e10.safe):
        return "not known"
    safe = f"{number(base.safe)} psi" if base.safe == e10.safe else f"{number(base.safe)} psi, or {number(e10.safe)} psi with 10% ethanol,"
    return f"not known, but {safe} is legal in any case"


def limits_dict(limits: Limits | None) -> dict | None:
    """The three limits for the API. ``safe`` is legal in any case, and anything above ``barred`` is illegal in any case."""
    if limits is None:
        return None
    one = lambda x: {"psi": x.psi, "safe": x.safe if isfinite(x.safe) else None, "barred": x.barred if isfinite(x.barred) else None}                 # noqa: E731
    known = limits[BASE].psi is not None and limits[E10].psi is not None
    return {"base": one(limits[BASE]), "e10": one(limits[E10]), "e15": one(limits[E15]), "text": capital(limits_text(limits)), "unit": "psi",
            "data_class": DataClass.REPORTED if known else DataClass.UNAVAILABLE}


def class_of(day: Day) -> tuple[str, str]:
    """The class of a day on the map: an id that is the same on every date, and its name in the legend."""
    if day.exempt:
        return "exempt", "Outside the federal rule"
    if day.limits is None:
        return "none", "No summer limit on this date"
    base, e10, _ = day.limits
    if base.psi is None or e10.psi is None:
        return "unknown", "Not known"
    return f"{base.psi:g}/{e10.psi:g}", capital(limits_text(day.limits))


# ---------------------------------------------------------------------------
# Reasons
# ---------------------------------------------------------------------------
def _until(end: date | None) -> str:
    return f" until {day_text(end)}" if end else ""


def _why_unknown(book: Book, r: Ruling, d: date) -> str:
    name = short(book, r.program)
    if r.open_point == "lead":
        soon = tighter_soon(r.program, d)
        return f"Filling stations must meet {number(soon[1][BASE])} psi from {day_text(soon[0])}. Terminals have to change before that, on a day that {name} does not give."
    if r.open_point == "dates":
        return f"{capital(name)} has ended. The notices that ended it do not give the days of its season."
    if r.open_point == "emissions":
        return "Reformulated gasoline had to meet a limit on emissions then, not on pressure. So there is no number for this date."
    if r.open_point == "no_statement":
        return f"EPA's waiver covers {name}, but BARREL has no statement by the state. So it is not known whether the state kept its limit."
    if r.open_point == "state_unknown":
        return f"EPA's waiver covers {name}. What the state did about it is not known. {book.told(r.answer.notes) or ''}".strip()
    base = r.limits[BASE].psi
    if r.open_point == "base_only":
        return f"EPA's waiver allows {number(base)} psi before ethanol goes in. It gives no number for the finished blend."
    if any(w.effect == "EARLY_WINTER" for w in r.waivers):
        return "EPA allowed winter gasoline early. The limit moved to each place's winter class, which is not public."
    if any(w.winter for w in r.waivers):
        return "EPA's waiver lets winter gasoline in, but gives no number for its pressure."
    if base is not None:
        return f"EPA's waiver allows {number(base)} psi. It does not say if a blend with ethanol may have more."
    return f"{capital(name)} was set aside. The new number is not public. {book.told(r.answer.notes) or '' if r.answer else ''}".strip()


def explain(book: Book, r: Ruling, d: date, end: date | None) -> str:
    """What one rule does on one day. ``end`` is the last day with this limit."""
    name = short(book, r.program)
    if r.open_point:
        return _why_unknown(book, r, d)
    if r.action == "applies":
        return f"{capital(name)} applies{_until(end)}."
    if r.action == "kept":
        return f"EPA does not enforce {name} under its waiver, but the state kept it. It applies{_until(end)}."
    who = "A waiver by EPA sets" if r.program.layer == "federal" else "The state sets" if not r.waivers else "A waiver by EPA and the state's own order set"
    return f"{who} {name} aside{_until(end)}. Its own limit is {limits_text(r.written)}."


def reason(book: Book, day: Day, d: date, end: date | None) -> str:
    """Why a place has this limit on this day."""
    if day.exempt:
        return "The federal summer limit does not reach this state. BARREL has not researched the state's own fuel rules."
    if day.limits is None:
        return f"No federal or state summer limit applies{_until(end)}. In winter most states use the classes of ASTM D4814, whose table is not public."
    return explain(book, day.governing, d, end)


def warnings(book: Book, day: Day, programs: list[Program], d: date, level: str) -> list[str]:
    """The file's own warnings about the rules that count here on this day.

    Some rules only say how much extra pressure an ethanol blend gets. Where no blend gets any, as in areas with reformulated gasoline, a doubt about them changes nothing.
    Nor does a doubt about 10 to 15% ethanol where its limit is known after all, because the state followed a waiver.
    """
    limiting, extra = {r.program.id for r in day.rulings}, day.limits is None or day.limits[BASE] != day.limits[E10]
    settled = day.limits is not None and day.limits[E15].psi is not None
    return list(dict.fromkeys(w for p in programs if (w := book.caution(p, d)) and not (settled and w.startswith("E15"))
                              and (p.id in limiting or (extra and (s := p.season(level)) and s.holds(d)))))


#: Until 2021 the federal table had 7.8 psi for ozone areas in these places too. The file names them under "Older federal 7.8 psi areas", and nobody mapped them.
NOT_MAPPED = frozenset("AZ AR CA DC KS MD MS MO NM OK VA".split())


def older_areas(book: Book, state: str, day: Day, d: date) -> list[str]:
    """A caution where the ordinary limit is shown and a part of the state may have had a stricter one."""
    if d.year >= 2021 or state not in NOT_MAPPED or not day.governing or day.governing.program.id != "FED_90":
        return []
    return [f"The federal 7.8 psi limit also held in ozone areas of {book.state_name(state)} then. BARREL has not mapped them, so a part of the state may have had that limit."]


# ---------------------------------------------------------------------------
# 10 to 15% ethanol
# ---------------------------------------------------------------------------
def law(book: Book) -> tuple[date, dict]:
    """The law that gave 10 to 15% ethanol the extra pressure for good, and the day it was signed."""
    statute = book.raw["e15"]["statute"]
    return date.fromisoformat(statute["signed"]), statute


def e15(book: Book, state: str, day: Day, d: date) -> dict:
    """What 10 to 15% ethanol may reach, and whether the new law leaves that open."""
    signed, _ = law(book)
    if day.exempt:
        return {"text": "The federal rule does not reach this state. BARREL has not researched the state's own fuel rules.", "open_question": False}
    if day.limits is None:
        return {"text": "No summer limit applies on this date, so 10 to 15% ethanol needs no extra pressure.", "open_question": False}
    base, e10, high = day.limits
    after = signed <= d and book.is_public(signed)
    narrow = [p for p in (*day.e15_by, day.governing.program) if p.e15_rule == "E10_ONLY"]
    open_question = after and bool(narrow or any(p.e15_rule == "UNKNOWN" for p in day.e15_by))
    law_text = f" Whether the law of {day_text(signed)} overrides the state's rule is an open legal question."
    if high.psi is None:
        known = [w for p in day.e15_by if (w := book.caution(p, d)) and w.startswith("E15")]
        text = known[0] if known else "The limit for 10 to 15% ethanol is not known here."
        return {"text": text + (law_text if open_question else ""), "open_question": open_question}
    if base.psi is not None and e10.psi is not None and high.psi < e10.psi:
        who = f"{book.state_name(state)}'s own rule gives" if narrow else "Federal law gave"
        return {"text": f"10 to 15% ethanol must meet {number(high.psi)} psi. {who} the extra pressure to 9 to 10% ethanol only.{law_text if open_question else ''}",
                "open_question": open_question}
    if e10.psi is not None and base.psi is not None and e10.psi > base.psi:
        since = f", under the law of {day_text(signed)}" if after and not day.governing.waivers else ""
        text = f"10 to 15% ethanol may reach {number(high.psi)} psi, the same as 10% ethanol{since}."
        return {"text": " ".join([text, *e15_cautions(book, state, day, d)]), "open_question": False}
    return {"text": f"No ethanol blend gets extra pressure here. 10 to 15% ethanol must meet {number(high.psi)} psi.", "open_question": False}


#: Here the researchers read the rule of one area only: Detroit, and the suburbs of Louisville. The file says so in the note of "states_not_read".
READ_IN_PART = ("MI", "IN")


def e15_cautions(book: Book, state: str, day: Day, d: date) -> list[str]:
    """States whose own fuel rule nobody read, and states that print EPA's old range."""
    found = []
    if state in book.raw["e15"]["states_not_read"]["states"] or (state in READ_IN_PART and not any(r.program.layer == "state" for r in day.rulings)):
        found.append(f"This is the federal answer for 10 to 15% ethanol. BARREL has not read {book.state_name(state)}'s own fuel rule, so check it.")
    if state in ("MN", "OR") and law(book)[0] <= d and book.is_public(law(book)[0]):                 # the file names these two in "states_that_wait_for_the_cfr"
        found.append(f"{book.state_name(state)}'s rule points to EPA's printed rule, which still gives the extra pressure to 9 to 10% ethanol only. EPA has to update it.")
    return found


# ---------------------------------------------------------------------------
# Waivers and notices
# ---------------------------------------------------------------------------
def waiver_dict(book: Book, w: Waiver) -> dict:
    names = "Lower 48 states" if len(w.states) == 49 else listed(sorted(book.state_name(s) for s in w.states))
    return {"id": w.id, "name": w.name, "effect": w.effect, "issued": w.issued, "start": w.start, "end": w.end, "states": sorted(w.states), "where": names, "counties": sorted(w.counties),
            "notes": book.told(w.notes, w.end), "source_ids": list(w.source_ids)}


def sold_later(book: Book, fips: str, d: date) -> list[str]:
    """Barrels that came in under a waiver can outlive it. An answer for the weeks after it has to say so, unless a new waiver runs."""
    place, found = place_of(book, fips), []
    for w in place.waivers:
        if w.id in SOLD_LATER and w.end < d <= w.end + SELLING_OFF and any(p.id in w.lifts for p in programs_on(book, place, w.end)):
            if not any(x.start <= d <= x.end and w.lifts.keys() & x.lifts.keys() for x in place.waivers):
                found.append(f"A waiver ended here on {day_text(w.end)}. Barrels that were in pipelines or certified by that day may still be sold until they are used up.")
    return found


def notices(book: Book, d: date) -> list[dict]:
    """What a trader has to know before reading the limits of a day: waivers in force, the new law, and the age of the file."""
    found = []
    for w in book.waivers:
        if w.start <= d <= w.end:
            found.append({"id": w.id, "kind": "waiver", "title": f"{w.name.split(', in force')[0]}, until {day_text(w.end)}", "text": book.told(w.notes, w.end) or "", "start": w.start, "end": w.end,
                          "states": sorted(w.states), "source_ids": list(w.source_ids)})
    signed, statute = law(book)
    if d >= signed and book.is_public(signed):
        ours, kept = "Our reading: ", statute["not_changed"]                    # the file marks a reading that the law does not spell out
        same = f"By our reading it does not change {kept.removeprefix(ours)}" if kept.startswith(ours) else f"It does not change {kept}"
        text = (f"{statute['changes'][0]} {same} Whether it overrides the states' own rules is an open legal question. "
                f"{book.raw['e15']['open_question']} {statute['status_of_epa_rules']}")
        found.append({"id": "E15_LAW", "kind": "law", "title": f"Since {day_text(signed)} the ethanol allowance covers 10 to 15% ethanol too", "text": text, "start": signed, "end": None, "states": [],
                      "source_ids": [*statute["source_ids"], *book.raw["e15"]["open_question_source_ids"]]})
    if d > book.checked_on:
        found.append({"id": "AGE", "kind": "age", "title": f"The rules were last checked on {day_text(book.checked_on)}",
                      "text": "A new waiver, rule or court decision can change any later date.", "start": book.checked_on, "end": None, "states": [], "source_ids": []})
    return found


# ---------------------------------------------------------------------------
# Sources
# ---------------------------------------------------------------------------
def source_dicts(book: Book, ids, quotes: bool = True) -> list[dict]:
    """The sources behind an answer, each once, with a page that a person can open. Long lists go without the quotes."""
    found = []
    for id_ in dict.fromkeys(ids):
        s = book.sources[id_]
        title = s["title"].removesuffix(" (eCFR bulk file)") if s.get("human_url") else s["title"]          # the link goes to the page, not to the file that the researchers read
        found.append({"id": id_, "publisher": s["publisher"], "title": title, "url": s.get("human_url") or s["url"], "date": s.get("date"), "accessed": s["accessed"],
                      "quote": s.get("quote") if quotes else None, "reference": s.get("reference"), "note": s.get("note") if quotes else None})
    return found
