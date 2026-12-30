"""US gasoline specifications: which gasoline can be sold where, on what date?

The rest of BARREL uses this module. The work is split by question:

* ``specs_book.py``: what the reference files say, and when each rule became public.
* ``specs_engine.py``: how the rules of one place combine on one day.
* ``specs_areas.py``: the areas that the rules make, the grade each one needs, and the demand behind it.
* ``specs_check.py``: is a blend legal? ``specs_lanes.py``: does it fit a grade that a pipeline publishes?
* ``specs_views.py`` and ``specs_answers.py``: the answers as the screen shows them. ``specs_text.py``: the words.

Federal rules, state rules, the dates of refineries, terminals and stations, and commercial grades stay apart. Where a
specification is not public, or nobody could find out what a state did, the answer is "unknown". Every answer is a
function of the date asked for. Nothing here reads the clock.
"""

from __future__ import annotations

from datetime import date

from ..store.repo import Repo
from .specs_answers import area_on, check_blend, rule_name
from .specs_areas import county_at, parts
from .specs_book import book, day_text, stamp
from .specs_check import KINDS, NO, OCTANES, UNKNOWN, YES, Blend, joint, validate
from .specs_engine import on_day, period, place_of, programs_on
from .specs_text import sold_later, source_dicts, warnings
from .specs_views import FIRST_DAY, calendar, changes, fragmentation, last_day, map_on, options

#: Names of gasoline grades elsewhere in BARREL that differ from the types here.
TYPES = {"GASOLINE_CONV": "CONVENTIONAL", "GASOLINE_RFG": "RFG"}
STATUS = {YES: "passed", NO: "failed", UNKNOWN: "not_checked"}


def delivery_check(repo: Repo, *, grade: str, place: str, lat: float, lon: float, on: date, rvp_psi: float | None = None) -> dict:
    """May a barrel enter the terminals of a place on the day it lands? The scenario tools ask this question.

    A pressure counts as the trade states it: before ethanol for CBOB, after ethanol for RBOB. The blend holds 10% ethanol.
    ``text`` ends with barrels that may outlive a waiver and with the file's own warning about the rule, if there are any. ``date`` is
    the last day with the same limit, and ``sources`` are the documents behind the rule. A ``LookupError`` means that no rule here
    covers the place, grade or date.
    """
    b = book(repo)
    if not FIRST_DAY <= on <= last_day(b):
        raise LookupError(f"The gasoline rules cover {day_text(FIRST_DAY)} to {day_text(last_day(b))} only.")
    kind = TYPES.get(grade, grade)
    if kind not in KINDS:
        raise LookupError(f"The gasoline rules do not cover {grade}.")
    county = b.counties.get(county_at(lat, lon))
    if county is None:
        raise LookupError(f"The gasoline rules do not cover {place}.")
    blend = Blend(kind, rvp_psi)
    validate(blend)
    answer, check = joint(b, blend, county.state, parts(b, county.fips, on.year), on, "terminal")
    here, end = place_of(b, county.fips, on.year), period(b, county.fips, on, "terminal").end
    words = ["No clear answer."] if answer == UNKNOWN else []
    words.append(check.text)
    if end and check.id == "pressure":
        words.append(f"This limit holds until {day_text(end)}.")
    doubts = warnings(b, on_day(b, here, on, "terminal"), programs_on(b, here, on), on, "terminal")
    words += [*sold_later(b, county.fips, on), *(w for w in doubts if not w.startswith("E15"))]                              # this blend holds 10% ethanol
    return {"status": STATUS[answer], "text": " ".join(words), "rule": rule_name(b, check), "date": end and end.isoformat(), "sources": source_dicts(b, check.source_ids, quotes=False)}


__all__ = ["Blend", "KINDS", "OCTANES", "area_on", "calendar", "changes", "check_blend", "delivery_check", "fragmentation", "map_on", "options", "stamp"]
