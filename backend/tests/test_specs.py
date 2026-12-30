"""The gasoline rules: the limit of a place on a day, the delivery check, pipeline grades, and what the screen shows.

Most of these tests need only the reference files. The dates in them come from the sources that the files name.
"""

import copy
import json
import re
from datetime import date, timedelta
from math import inf

import pandas as pd
import pytest

from barrel.analytics import specs as S
from barrel.analytics import specs_answers as N
from barrel.analytics import specs_areas as A
from barrel.analytics import specs_book as K
from barrel.analytics import specs_check as C
from barrel.analytics import specs_engine as E
from barrel.analytics import specs_lanes as L
from barrel.analytics import specs_text as T
from barrel.analytics.specs_check import NO, UNKNOWN, YES, Blend
from barrel.config import get_settings
from barrel.core.taxonomy import PADDS

ONE = timedelta(days=1)
JULY = date(2027, 7, 15)
LAW = date(2026, 12, 23)
day = date.fromisoformat


@pytest.fixture(scope="module")
def b() -> K.Book:
    """Everything that the reference files hold."""
    return K._book(K.rule_file(), None)


def known_on(when: str) -> K.Book:
    """The rules as somebody could know them on an earlier day."""
    return K._book(K.rule_file(), day(when))


def limits(b, fips: str, when, level: str = "retail"):
    """The limits without ethanol, with 10% and with 10 to 15%. ``None``: no limit applies."""
    found = E.on_day(b, E.place_of(b, fips), when if isinstance(when, date) else day(when), level)
    if found.exempt:
        return "exempt"
    out = found.limits and tuple("unknown" if x.psi is None else x.psi for x in found.limits)
    return "unknown" if out == ("unknown",) * 3 else out


# ---------------------------------------------------------------------------
# The answers of the researcher who built the reference file
# ---------------------------------------------------------------------------
#: County, day, where in the chain, and the limits in psi without ethanol, with 10% and with 10 to 15%.
#: Three answers for 15% ethanol changed on 29 December 2026: Illinois (twice) and Utah. A second researcher found that the clause of these states
#: lasts only until ASTM D4814 takes it in, and corrected the file to "unknown".
CASES = {
    "36061 New York County, NY": [("2027-07-01", "retail", (7.4, 7.4, 7.4)), ("2026-07-01", "retail", (9.0, 9.0, 9.0))],
    "36001 Albany County, NY": [("2027-07-01", "retail", (9.0, 9.0, 9.0)), ("2027-05-10", "terminal", (9.0, 9.0, 9.0))],
    "17031 Cook County, IL": [("2027-07-01", "retail", (7.4, 7.4, 7.4)), ("2026-07-01", "retail", (9.0, 10.0, 10.0))],
    "17037 DeKalb County, IL": [("2025-07-01", "retail", (9.0, 10.0, "unknown")), ("2027-07-01", "retail", (9.0, 10.0, "unknown"))],
    "13121 Fulton County, GA": [("2018-07-01", "retail", (7.8, 8.8, 7.8)), ("2020-07-01", "retail", (9.0, 10.0, "unknown")), ("2027-07-01", "retail", (9.0, 10.0, "unknown")),
        ("2026-08-30", "retail", (9.0, 10.0, 10.0))],
    "04013 Maricopa County, AZ": [("2026-12-29", "retail", (13.5, 14.5, 14.5)), ("2027-01-20", "retail", (9.0, 9.0, 9.0)), ("2027-04-15", "retail", (10.0, 11.0, 11.0)),
        ("2027-07-15", "terminal", (7.0, 7.0, 7.0)), ("2026-07-15", "retail", (9.0, 10.0, 10.0))],
    "06037 Los Angeles County, CA": [("2026-07-15", "retail", (7.2, 7.2, 7.2)), ("2026-10-15", "retail", "unknown"), ("2027-07-15", "retail", (7.2, 7.2, 7.2))],
    "48201 Harris County, TX": [("2027-07-15", "retail", (7.4, 7.4, 7.4)), ("2026-07-15", "retail", (9.0, 10.0, 10.0))],
    "48453 Travis County, TX": [("2026-07-15", "retail", (9.0, 10.0, 10.0)), ("2027-07-15", "retail", (7.8, 7.8, 7.8)), ("2027-09-25", "retail", (7.8, 7.8, 7.8)),
        ("2026-09-25", "retail", (10.0, 11.0, 11.0)), ("2027-10-05", "retail", None)],
    "48141 El Paso County, TX": [("2027-07-15", "retail", (7.0, 7.0, 7.0))],
    "26163 Wayne County, MI": [("2027-07-15", "retail", (7.0, 8.0, 7.0)), ("2027-05-15", "terminal", "unknown"), ("2026-07-15", "retail", (9.0, 10.0, 10.0))],
    "32031 Washoe County, NV": [("2027-07-15", "retail", (7.8, 8.8, 7.8)), ("2024-07-15", "retail", (7.8, 8.8, 7.8)), ("2026-07-15", "retail", (9.0, 10.0, 10.0))],
    "32003 Clark County, NV": [("2027-07-15", "retail", (9.0, 10.0, 9.0)), ("2027-12-15", "retail", (13.5, 13.5, 13.5))],
    "51810 Virginia Beach city, VA": [("2027-07-15", "retail", (7.4, 7.4, 7.4))],
    "51161 Roanoke County, VA": [("2027-07-15", "retail", (9.0, 10.0, 9.0)), ("2024-07-15", "retail", (9.0, 10.0, "unknown")), ("2026-07-15", "retail", (9.0, 10.0, 10.0)),
        ("2020-07-15", "retail", (9.0, 10.0, 9.0))],
    "21111 Jefferson County, KY": [("2025-07-15", "retail", (7.4, 7.4, 7.4)), ("2027-07-15", "retail", (9.0, 10.0, 10.0))],
    "23031 York County, ME": [("2027-07-15", "retail", (9.0, 9.0, 9.0)), ("2021-07-15", "retail", (7.4, 7.4, 7.4)), ("2026-07-15", "retail", "unknown")],
    "50007 Chittenden County, VT": [("2026-07-15", "retail", (9.0, 10.0, "unknown")), ("2027-07-15", "retail", (9.0, 9.0, 9.0))],
    "18019 Clark County, IN": [("2025-07-15", "retail", (7.8, 8.8, 7.8)), ("2027-07-15", "retail", (7.8, 8.8, 7.8)), ("2026-07-15", "retail", (9.0, 10.0, 10.0))],
    "02020 Anchorage, AK": [("2027-07-15", "retail", "exempt")],
    "08031 Denver County, CO": [("2027-07-15", "retail", (7.4, 7.4, 7.4)), ("2015-07-15", "retail", (7.8, 8.8, 7.8))],
    "29095 Jackson County, MO": [("2010-07-15", "retail", (7.0, 8.0, 7.0)), ("1999-07-15", "retail", (7.2, 8.2, 7.2))],
    "42003 Allegheny County, PA": [("2010-07-15", "retail", (7.8, 7.8, 7.8))],
    "04019 Pima County, AZ": [("2027-07-15", "retail", (9.0, 10.0, 10.0))],
    "48245 Jefferson County, TX": [("2027-05-15", "terminal", (9.0, 10.0, 10.0)), ("2027-07-15", "retail", (7.8, 8.8, 8.8))],
    "01073 Jefferson County, AL": [("2005-07-15", "retail", (7.0, 8.0, 7.0)), ("2027-07-15", "retail", (9.0, 10.0, 9.0)), ("2026-07-15", "retail", (9.0, 10.0, "unknown"))],
    "24005 Baltimore County, MD": [("2027-07-15", "retail", (7.4, 7.4, 7.4))],
    "24043 Washington County, MD": [("2027-07-15", "retail", (9.0, 10.0, 10.0))],
    "34017 Hudson County, NJ": [("2026-07-15", "retail", (9.0, 9.0, 9.0)), ("2026-05-10", "terminal", (9.0, 9.0, 9.0)), ("2027-07-15", "retail", (7.4, 7.4, 7.4)),
        ("2025-07-15", "retail", (7.4, 7.4, 7.4))],
    "09003 Hartford County, CT": [("2026-07-15", "retail", (9.0, 9.0, 9.0)), ("2027-07-15", "retail", (7.4, 7.4, 7.4))],
    "44007 Providence County, RI": [("2026-07-15", "retail", (9.0, 10.0, 10.0)), ("2026-09-05", "retail", "unknown")],
    "25025 Suffolk County, MA": [("2026-07-15", "retail", (9.0, 10.0, 10.0))],
    "24510 Baltimore city, MD": [("2026-07-15", "retail", (9.0, 10.0, 7.4))],
    "24015 Cecil County, MD": [("2026-07-15", "retail", (9.0, 10.0, 8.3))],
    "24023 Garrett County, MD": [("2026-07-15", "retail", (9.0, 10.0, 10.0))],
    "11001 District of Columbia, DC": [("2026-07-15", "retail", (9.0, 10.0, 10.0))],
    "42101 Philadelphia County, PA": [("2026-07-15", "retail", (9.0, 10.0, 10.0))],
    "10001 Kent County, DE": [("2026-07-15", "retail", (9.0, 10.0, 10.0))],
    "33011 Hillsborough County, NH": [("2026-07-15", "retail", (9.0, 10.0, 10.0))],
    "17167 Sangamon County, IL": [("2027-07-15", "retail", (9.0, 10.0, "unknown")), ("2026-07-15", "retail", (9.0, 10.0, 10.0))],
    "53033 King County, WA": [("2027-07-15", "retail", (9.0, 10.0, 9.0)), ("2026-07-15", "retail", (9.0, 10.0, "unknown"))],
    "49035 Salt Lake County, UT": [("2027-07-15", "retail", (7.8, 8.8, "unknown")), ("2026-05-10", "terminal", (9.0, 10.0, 10.0)), ("2026-07-15", "retail", (9.0, 10.0, "unknown"))],
    "08041 El Paso County, CO": [("2027-07-15", "retail", (9.0, 10.0, 9.0))],
    "37119 Mecklenburg County, NC": [("2027-07-15", "retail", (9.0, 10.0, 10.0)), ("2023-07-15", "retail", (9.0, 10.0, 10.0)), ("2018-07-15", "retail", (9.0, 10.0, 9.0))],
    "27053 Hennepin County, MN": [("2027-07-15", "retail", (9.0, 10.0, 10.0))],
    "12086 Miami-Dade County, FL": [("2027-07-15", "retail", (9.0, 10.0, "unknown")), ("2026-07-15", "retail", (9.0, 10.0, 10.0)),
        ("2026-08-15", "retail", (9.0, 10.0, "unknown"))],
    "47037 Davidson County, TN": [("2027-07-15", "retail", (9.0, 10.0, "unknown"))],
    "55025 Dane County, WI": [("2027-07-15", "retail", (9.0, 10.0, "unknown")), ("2025-07-15", "retail", (9.0, 10.0, 10.0)), ("2026-07-15", "retail", (9.0, 10.0, 10.0))],
    "55079 Milwaukee County, WI": [("2025-07-15", "retail", (7.4, 7.4, 7.4))],
    "19153 Polk County, IA": [("2027-07-15", "retail", (9.0, 10.0, "unknown")), ("2026-07-15", "retail", (9.0, 10.0, "unknown"))],
    "29051 Cole County, MO": [("2027-07-15", "retail", (9.0, 10.0, "unknown")), ("2026-07-15", "retail", (9.0, 10.0, 10.0))],
    "46099 Minnehaha County, SD": [("2027-07-15", "retail", (9.0, 10.0, 10.0))],
    "39049 Franklin County, OH": [("2027-07-15", "retail", (9.0, 10.0, 10.0))],
}


@pytest.mark.parametrize("fips, when, level, want", [pytest.param(k[:5], d, level, want, id=f"{k[6:]}, {d}, {level}") for k, rows in CASES.items() for d, level, want in rows])
def test_the_answers_of_the_researcher(b, fips, when, level, want):
    assert limits(b, fips, when, level) == want


def test_the_cases_name_their_counties(b):
    assert sum(map(len, CASES.values())) == 107
    assert {k: f"{k[:5]} {b.counties[k[:5]].long_name}, {b.counties[k[:5]].state}" for k in CASES} == {k: k for k in CASES}


# ---------------------------------------------------------------------------
# First and last days
# ---------------------------------------------------------------------------
#: County, where in the chain, first and last day, the limits inside, and the limits on the day before and the day after. Without ethanol and with 10%.
SEASONS = [
    # The federal 9.0 psi limit binds terminals a month before stations
    ("39049", "terminal", "2027-05-01", "2027-09-15", (9.0, 10.0), None, None),
    ("39049", "refinery", "2027-05-01", "2027-09-15", (9.0, 10.0), None, None),
    ("39049", "retail", "2027-06-01", "2027-09-15", (9.0, 10.0), None, None),
    # So does the rule for reformulated gasoline
    ("17031", "terminal", "2027-05-01", "2027-09-15", (7.4, 7.4), None, None),
    ("17031", "retail", "2027-06-01", "2027-09-15", (7.4, 7.4), None, None),
    # The federal 7.8 psi limit starts everywhere on 1 June. In May its terminals have 9.0 psi
    ("32031", "terminal", "2027-06-01", "2027-09-15", (7.8, 8.8), (9.0, 10.0), None),
    ("32031", "terminal", "2027-05-01", "2027-05-31", (9.0, 10.0), None, (7.8, 8.8)),
    ("32031", "retail", "2027-06-01", "2027-09-15", (7.8, 8.8), None, None),
    # New York and Vermont start stations with the terminals
    ("36001", "retail", "2027-05-01", "2027-09-15", (9.0, 9.0), None, None),
    ("50007", "retail", "2027-05-01", "2027-09-15", (9.0, 9.0), None, None),
    # Two Texas rules end later than the federal season
    ("48453", "terminal", "2027-05-01", "2027-10-01", (7.8, 7.8), None, None),
    ("48453", "retail", "2027-06-01", "2027-10-01", (7.8, 7.8), None, None),
    ("48141", "terminal", "2027-05-01", "2027-09-16", (7.0, 7.0), None, None),
    ("48141", "retail", "2027-06-01", "2027-09-16", (7.0, 7.0), None, None),
    # Michigan's rule for Detroit dates stations only. Its terminals change on a day in May that the rule does not give
    ("26163", "terminal", "2027-05-01", "2027-05-31", "unknown", None, (7.0, 8.0)),
    ("26163", "terminal", "2027-06-01", "2027-09-15", (7.0, 8.0), "unknown", None),
    ("26163", "retail", "2027-06-01", "2027-09-15", (7.0, 8.0), None, None),
    # California binds refiners a month before terminals. Their flat limit is 7.0 psi, or 6.9 without ethanol
    ("06037", "refinery", "2027-03-01", "2027-10-31", (6.9, 7.0), None, None),
    ("06037", "terminal", "2027-04-01", "2027-10-31", (7.2, 7.2), None, None),
    ("06037", "retail", "2027-04-01", "2027-10-31", (7.2, 7.2), None, None),
    ("06051", "terminal", "2027-05-01", "2027-09-30", (7.2, 7.2), None, None),
    ("06001", "refinery", "2027-04-01", "2027-10-31", (6.9, 7.0), None, None),
    ("06001", "terminal", "2027-05-01", "2027-10-31", (7.2, 7.2), None, None),
    ("06023", "terminal", "2027-06-01", "2027-09-30", (7.2, 7.2), (9.0, 10.0), None),
    ("06053", "retail", "2027-06-01", "2027-10-31", (7.2, 7.2), None, None),
    # Phoenix has a limit all year, in steps. The rule dates stations only
    ("04013", "retail", "2027-04-01", "2027-04-30", (10.0, 11.0), (9.0, 9.0), (9.0, 9.0)),
    ("04013", "retail", "2027-06-01", "2027-09-30", (7.0, 7.0), (9.0, 9.0), (9.0, 9.0)),
    ("04013", "terminal", "2027-06-01", "2027-09-30", (7.0, 7.0), "unknown", (9.0, 9.0)),
    # Las Vegas has a cap in winter
    ("32003", "retail", "2026-10-01", "2027-03-31", (13.5, 13.5), None, None),
]


@pytest.mark.parametrize("fips, level, first, last, inside, before, after", SEASONS)
def test_a_season_holds_on_its_first_and_its_last_day(b, fips, level, first, last, inside, before, after):
    look = lambda d: found if (found := limits(b, fips, d, level)) in (None, "unknown") else found[:2]
    assert [look(day(first) - ONE), look(day(first)), look(day(last)), look(day(last) + ONE)] == [before, inside, inside, after]


def test_every_rule_starts_and_ends_on_the_days_that_the_file_gives(b):
    """The table above names the kinds of season. This walks through every rule with one limit for its whole season, straight from the file."""
    seen = 0
    for raw in b.raw["programs"]:
        county = next((f for f, covers in b.covers.items() if any(c.program_id == raw["id"] and c.on(JULY) and not c.partial for c in covers)), "39049" if raw["is_default"] else None)
        if county is None or raw["rvp_schedule"] or raw["summer_rvp_max_psi"] is None:
            continue
        for level, name in (("terminal", "terminal_season"), ("retail", "retail_season")):
            season = raw[name]
            if season and season["start_mmdd"]:
                first, last = day(f"2027-{season['start_mmdd']}"), day(f"2027-{season['end_mmdd']}")
                binds = [raw["id"] in {r.program.id for r in E.on_day(b, E.place_of(b, county), d, level).rulings} for d in (first - ONE, first, last, last + ONE)]
                assert binds == [False, True, True, False], (raw["id"], level)
                seen += 1
    assert seen >= 25


def test_refineries_terminals_and_stations_differ_in_spring(b):
    assert [limits(b, "39049", "2027-05-15", x) for x in K.LEVELS] == [(9.0, 10.0, 10.0), (9.0, 10.0, 10.0), None]
    assert [limits(b, "06037", "2027-03-15", x) for x in K.LEVELS] == [(6.9, 7.0, 7.0), None, None]
    assert [limits(b, "04013", "2027-05-15", x) for x in ("terminal", "retail")] == ["unknown", (9.0, 9.0, 9.0)]


def test_a_season_can_cross_the_new_year_and_february_can_end_on_the_29th():
    winter, lent = K.Window(1001, 331), K.Window(201, 229)
    assert [winter.holds(day(d)) for d in ("2026-09-30", "2026-10-01", "2026-12-31", "2027-01-01", "2027-03-31", "2027-04-01")] == [False, True, True, True, True, False]
    assert lent.turns(2027) == (date(2027, 2, 1), date(2027, 3, 1)) and lent.turns(2028) == (date(2028, 2, 1), date(2028, 3, 1)) and lent.holds(date(2028, 2, 29))
    assert winter.around(date(2027, 1, 5)) == (date(2026, 10, 1), date(2027, 3, 31)) and winter.around(date(2027, 5, 1)) == (date(2027, 10, 1), date(2028, 3, 31))


# ---------------------------------------------------------------------------
# How rules combine
# ---------------------------------------------------------------------------
def test_the_federal_limit_reaches_the_lower_48_states_only(b):
    for state, counties in b.states.items():
        assert all((limits(b, f, JULY) == "exempt") is (state in ("AK", "HI")) for f in counties), state
        if state not in ("AK", "HI"):
            assert all("FED_90" in {r.program.id for r in E.on_day(b, E.place_of(b, f), JULY, "retail").rulings} for f in counties), state


def test_the_strictest_rule_in_season_wins(b):
    houston = E.on_day(b, E.place_of(b, "48201"), JULY, "retail")
    assert {r.program.id: r.limits[E.E10].psi for r in houston.rulings} == {"FED_90": 10.0, "RFG_MANDATORY": 7.4} and houston.governing.program.id == "RFG_MANDATORY"
    baltimore = E.on_day(b, E.place_of(b, "24005"), JULY, "retail")             # Maryland has the federal number as a rule of its own
    assert {"FED_90", "MD_RFG_74"} < {r.program.id for r in baltimore.rulings} and baltimore.limits[E.E10].psi == 7.4
    for area in A.areas(b, 2027).values():
        for when in ("2027-05-10", "2027-07-15", "2027-09-25"):
            found = E.on_day(b, area.place, day(when), "terminal")
            for r in found.rulings:
                assert all(x.safe <= y.safe and x.barred <= y.barred for x, y in zip(found.limits, r.limits)), (area.id, when, r.program.id)


def test_a_federal_waiver_does_not_lift_a_state_rule(b):
    """In summer 2026 EPA put the whole country on one 10 psi pool. Each state decided about its own rule."""
    status = lambda fips, when: E.on_day(b, E.place_of(b, fips), day(when), "retail").governing.action
    assert limits(b, "17031", "2026-07-15") == (9.0, 10.0, 10.0) and status("17031", "2026-07-15") == "lifted"                 # Chicago: a federal limit
    for kept in ("36061", "34017", "09003"):                                    # New York, New Jersey and Connecticut kept 9.0 psi
        assert limits(b, kept, "2026-07-15") == (9.0, 9.0, 9.0) and status(kept, "2026-07-15") == "kept"
    assert limits(b, "06037", "2026-07-15") == (7.2, 7.2, 7.2) and status("06037", "2026-07-15") == "kept"                      # so did California
    maine = E.on_day(b, E.place_of(b, "23031"), day("2026-07-15"), "retail")    # nobody could find out what Maine did
    assert limits(b, "23031", "2026-07-15") == "unknown" and maine.governing.open_point == "state_unknown"
    assert (maine.limits[E.E10].safe, maine.limits[E.E10].barred) == (9.0, 10.0)
    assert "not known" in T.reason(b, maine, day("2026-07-15"), None)


#: The first and the last day of a waiver or of a state's answer, and the limits at stations. Illinois gives the extra pressure to 9 to 10% ethanol only, and nobody knows what it did in 2022 and 2024.
ANSWERS = [
    ("50007", "2026-05-11", (9.0, 9.0, 9.0)), ("50007", "2026-05-12", (9.0, 10.0, "unknown")),
    ("06037", "2026-09-27", (7.2, 7.2, 7.2)), ("06037", "2026-09-28", "unknown"), ("06037", "2026-10-31", "unknown"), ("06037", "2026-11-01", None),
    ("48453", "2026-08-31", (9.0, 10.0, 10.0)), ("48453", "2026-09-01", "unknown"), ("48453", "2026-09-16", (10.0, 11.0, 11.0)), ("48453", "2026-10-01", (10.0, 11.0, 11.0)), ("48453", "2026-10-02", None),
    ("17031", "2022-08-26", (7.4, 7.4, 7.4)), ("17031", "2022-08-27", (11.5, 12.5, "unknown")), ("17031", "2022-09-15", (11.5, 12.5, "unknown")), ("17031", "2022-09-16", None),
    ("48141", "2023-08-27", (7.0, 7.0, 7.0)), ("48141", "2023-09-17", None), ("17031", "2024-07-31", (7.4, 7.4, 7.4)), ("17031", "2024-08-01", (9.0, 10.0, "unknown")),
    ("04013", "2026-10-31", (10.0, 11.0, 11.0)), ("04013", "2026-11-01", (11.5, 12.5, 12.5)), ("04013", "2026-12-01", (13.5, 14.5, 14.5)),
    # Letters of earlier years. Some give a pressure before ethanol only, and two give none
    ("47037", "2016-09-14", (9.0, 10.0, 9.0)), ("47037", "2016-09-13", (7.8, 8.8, 7.8)), ("37119", "2018-09-10", (9.0, 10.0, 9.0)), ("37119", "2018-09-15", (11.5, "unknown", "unknown")), ("37119", "2018-09-16", None),
    ("22071", "2021-09-15", (11.5, "unknown", "unknown")), ("22071", "2021-09-16", None), ("37119", "2021-06-06", (13.5, 13.5, 13.5)), ("37119", "2021-06-07", (9.0, 10.0, 10.0)), ("12086", "2021-05-20", None),
]


@pytest.mark.parametrize("fips, when, want", ANSWERS)
def test_waivers_and_state_answers_hold_on_their_last_day(b, fips, when, want):
    assert limits(b, fips, when) == want


def test_a_waiver_never_tightens_a_limit(b):
    seen = 0
    for year in range(2020, 2027):
        for area in A.areas(b, year).values():
            for d in E.turning_days(b, area.place, year):
                for r in (r for level in K.LEVELS for r in E.on_day(b, area.place, d, level).rulings if r.waivers):
                    assert all(x.safe >= y.safe and x.barred >= y.barred for x, y in zip(r.limits, r.written)), (area.id, d, r.program.id)
                    seen += 1
    assert seen > 5000


def test_the_letters_say_what_this_module_reads_into_them(b):
    """Four tables in the code hold facts from the notes in the file. This compares the two."""
    notes = {w.id: w.notes or "" for w in b.waivers}
    said = lambda *words: {id_ for id_, text in notes.items() if any(x in text for x in words)}
    assert said("At retail only", "Refiners could not make more of it", "already on its way") == set(K.WAIVER_LEVELS)
    assert said("before any ethanol goes in", "allowed 11.5 psi before ethanol, without a number") == set(K.BEFORE_ETHANOL)
    assert {w.id for w in b.waivers if w.effect == "REGIONAL_RVP_RELIEF" and any(x[0] is None for x in w.lifts.values())} == K.WINTER_LETTERS <= {id_ for id_, text in notes.items() if "winter gasoline" in text}
    for id_, (printed, replaced) in K.REPLACED.items():
        assert f"ran to {printed:%B} {printed.day}," in notes[id_] and f"on {replaced:%B} {replaced.day}" in notes[id_] and next(w for w in b.waivers if w.id == id_).end == replaced - ONE


def test_some_waivers_did_not_reach_the_whole_chain(b):
    arizona = [E.on_day(b, E.place_of(b, "04013"), day("2024-06-03"), x).limits[E.E10] for x in ("terminal", "retail")]             # EPA wrote "at retail only"
    assert [(x.psi, x.safe, x.barred) for x in arizona] == [(7.0, 7.0, 7.0), (None, 7.0, 9.0)]                                      # the file has no answer by the state, so 9.0 is not sure
    cheboygan = [limits(b, "26031", "2026-05-02", x) for x in K.LEVELS]         # a flood: winter gasoline that was on its way could still be delivered. That is no help to a refiner
    assert cheboygan == [(9.0, 10.0, 10.0), (13.5, "unknown", "unknown"), None] and limits(b, "26031", "2026-05-06", "terminal") == (9.0, 10.0, 10.0)
    assert [limits(b, "39049", "2020-05-10", x) for x in K.LEVELS[:2]] == [(9.0, 10.0, 10.0), "unknown"]                            # the pandemic: tanks could turn over later, but refiners had to stop on 1 May


def test_a_number_before_ethanol_is_a_number_for_the_base(b):
    """After Hurricane Florence EPA allowed 11.5 psi "before the addition of any ethanol". A blend from such a base is legal, whatever it reaches."""
    found = E.on_day(b, E.place_of(b, "37119"), day("2018-09-12"), "terminal")
    assert found.governing.open_point == "base_only" and found.limits[E.BASE].psi == 11.5 and (found.limits[E.E10].psi, found.limits[E.E10].safe) == (None, 11.5)
    assert T.reason(b, found, day("2018-09-12"), None) == "EPA's waiver allows 11.5 psi before ethanol goes in. It gives no number for the finished blend."
    ida = [E.on_day(b, E.place_of(b, "22071"), day(d), "terminal").governing.open_point for d in ("2021-09-01", "2021-09-02")]                      # the first letter spoke of the finished blend
    assert ida == ["no_number", "base_only"]


def test_a_letter_that_sets_reformulated_gasoline_aside_ends_the_old_limit_on_emissions(b):
    for fips, when in (("17031", "2020-05-10"), ("48201", "2017-09-05"), ("51041", "2018-09-12")):
        found = E.on_day(b, E.place_of(b, fips), day(when), "terminal")
        assert found.governing.program.kind == "RFG" and found.governing.open_point in ("no_number", "base_only") and found.limits[E.E10].safe >= 10.0, fips
    assert E.on_day(b, E.place_of(b, "17031"), day("2020-05-21"), "terminal").governing.open_point == "emissions"


def test_baltimore_is_known_by_the_federal_rule(b):
    """Maryland repeats the limit for reformulated gasoline from June on. The area then still has one rule on the calendar, from May to September."""
    rules = {E.on_day(b, E.place_of(b, f), day(d), "terminal").governing.program.kind for f in ("24005", "24510", "24031") for d in ("2027-05-01", "2027-05-31", "2027-06-01", "2027-09-15")}
    assert rules == {"RFG"}


def test_a_limit_that_is_not_known_still_has_two_ends(b):
    """Detroit's terminals in May: at least the 7.0 psi that stations need in June is legal, and more than the federal limit is not."""
    base, e10, _ = E.on_day(b, E.place_of(b, "26163"), day("2027-05-20"), "terminal").limits
    assert (base.psi, base.safe, base.barred) == (None, 7.0, 9.0) and (e10.psi, e10.safe, e10.barred) == (None, 8.0, 10.0)
    assert [C.judge((x, x), e10) for x in (8.0, 8.1, 10.0, 10.1)] == [YES, UNKNOWN, UNKNOWN, NO]


# ---------------------------------------------------------------------------
# True today, 29 December 2026
# ---------------------------------------------------------------------------
def test_phoenix_has_a_waiver_until_15_january_2027(b):
    for level in ("terminal", "retail"):
        assert [limits(b, "04013", d, level) for d in ("2026-12-29", "2027-01-15", "2027-01-16")] == [(13.5, 14.5, 14.5), (13.5, 14.5, 14.5), (9.0, 9.0, 9.0)]
    around = E.period(b, "04013", day("2026-12-29"), "terminal")
    assert (around.start, around.end) == (date(2026, 12, 1), date(2027, 1, 15)) and around.after.limits[E.BASE].psi == 9.0
    now = E.on_day(b, E.place_of(b, "04013"), day("2026-12-29"), "terminal").governing
    assert now.action == "lifted" and [w.id for w in now.waivers] == ["STATE_2026_15A"] and now.waivers[0].issued == date(2026, 12, 21)
    note = next(n for n in T.notices(b, day("2026-12-29")) if n["id"] == "STATE_2026_15A")
    assert "until 15 January 2027" in note["title"] and note["states"] == ["AZ"]
    assert not [n for n in T.notices(b, day("2027-01-16")) if n["kind"] == "waiver"]


def test_barrels_that_came_in_under_the_waiver_may_outlive_it(b):
    """EPA's letter for Phoenix lets barrels that were in pipelines or certified by 15 January be sold until they are used up. A plain "no" on 16 January would be wrong for them."""
    said = lambda d, fips="04013": T.sold_later(b, fips, day(d))
    assert [bool(said(d)) for d in ("2027-01-15", "2027-01-16", "2027-03-16", "2027-03-17")] == [False, True, True, False]
    assert "ended here on 15 January 2027" in said("2027-01-16")[0] and not said("2027-01-16", "04019")                 # Tucson had no such waiver
    assert {w.id for w in b.waivers if "used up" in (w.notes or "")} == K.SOLD_LATER


def test_the_law_of_december_2026_gives_e15_the_limit_of_e10(b):
    assert T.law(b)[0] == LAW and b.e15_allowed(LAW) and not b.e15_allowed(LAW - ONE)
    before = known_on("2026-12-22")
    assert limits(b, "39049", JULY) == (9.0, 10.0, 10.0) and limits(before, "39049", JULY) == (9.0, 10.0, 9.0)
    assert limits(b, "48201", JULY) == (7.4, 7.4, 7.4)                          # reformulated gasoline has no extra pressure to extend
    laws = lambda book, d: [n for n in T.notices(book, d) if n["kind"] == "law"]
    assert laws(b, LAW) and not laws(b, LAW - ONE) and not laws(before, JULY)


def test_the_effect_of_the_law_on_state_limits_is_an_open_question(b):
    """Virginia's own rule gives the extra pressure to 9 to 10% ethanol only. The law does not say whether it overrides such a rule."""
    said = lambda book, fips, state: T.e15(book, state, E.on_day(book, E.place_of(book, fips), JULY, "retail"), JULY)
    virginia = said(b, "51161", "VA")
    assert limits(b, "51161", JULY) == (9.0, 10.0, 9.0) and virginia["open_question"] and "open legal question" in virginia["text"]
    assert not said(known_on("2026-12-22"), "51161", "VA")["open_question"] and not said(b, "39049", "OH")["open_question"]
    assert "10.0 psi" in said(b, "39049", "OH")["text"] and "23 December 2026" in said(b, "39049", "OH")["text"]
    law = next(n for n in T.notices(b, JULY) if n["kind"] == "law")
    assert b.raw["e15"]["open_question"] in law["text"] and "By our reading it does not change RFG areas, California, Phoenix and state plan limits" in law["text"] and "Our reading:" not in law["text"]


def test_an_answer_for_e15_says_if_nobody_read_the_rule_of_the_state(b):
    """The file did not read 20 places, nor Michigan and Indiana outside two areas. "May reach 10.0 psi" alone would promise too much there."""
    said = lambda fips: T.e15(b, b.counties[fips].state, E.on_day(b, E.place_of(b, fips), JULY, "retail"), JULY)["text"]
    states = b.raw["e15"]["states_not_read"]
    assert "the rest of Michigan and Indiana" in states["note"] and len(states["states"]) == 20
    for fips in ("39049", "26031", "18097", "20091", "48375"):                  # Ohio, northern Michigan, Indianapolis, Kansas, Amarillo
        assert "may reach 10.0 psi" in said(fips) and "has not read" in said(fips), fips
    assert "has not read" not in said("26163") + said("18019") + said("37119") + said("17031") and "EPA's printed rule" in said("27053")


# ---------------------------------------------------------------------------
# What was known when
# ---------------------------------------------------------------------------
def test_a_view_of_the_past_does_not_know_later_waivers():
    december = known_on("2026-12-20")
    assert limits(december, "04013", "2026-12-26") == (13.5, 14.5, 14.5) and limits(december, "04013", "2026-12-28") == (9.0, 9.0, 9.0)
    spring = known_on("2026-03-24")                                             # EPA's first letter came the day after
    assert limits(spring, "17031", "2026-07-15") == (7.4, 7.4, 7.4) and limits(known_on("2026-03-25"), "17031", "2026-05-15", "terminal") == (9.0, 10.0, 10.0)
    assert limits(known_on("2010-01-01"), "17031", "2009-07-15")[:2] == limits(K._book(K.rule_file(), None), "17031", "2009-07-15")[:2]


def test_a_view_of_the_past_does_not_know_what_a_text_says_about_later_days(b):
    """The notes in the file were written in December 2026. A replay of 2024 must not read in them that a waiver was cut short, or that a law came."""
    early, late = known_on("2024-08-05"), known_on("2024-08-13")
    last = lambda book: next(w.end for w in book.waivers if w.id == "REG_2024_JOLIET_1")
    assert (last(early), last(late), last(b)) == (date(2024, 8, 20), date(2024, 8, 12), date(2024, 8, 12))                      # the first letter ran to 20 August, until EPA replaced it
    notes = lambda book, id_: next(T.waiver_dict(book, w)["notes"] for w in book.waivers if w.id == id_)
    assert "replaced" not in notes(early, "REG_2024_JOLIET_1") and "lost power" in notes(early, "REG_2024_JOLIET_1") and "replaced" in notes(b, "REG_2024_JOLIET_1")
    assert "January 15, 2027" in notes(known_on("2026-12-22"), "STATE_2026_15A")                                                 # a letter names its own last day
    text = "It holds until June 15, 2026. A change came in November 2025. The 2020 text stays. The new law is open."
    assert known_on("2026-01-05").told(text) == "A change came in November 2025. The 2020 text stays." and b.told(text) == text and early.told("In 2026 it ends.") is None
    indiana = b.programs["IN_CLARK_FLOYD_78"]
    assert b.caution(indiana, JULY) and not known_on("2026-06-01").caution(indiana, JULY) and known_on("2026-06-20").caution(indiana, JULY)
    assert limits(known_on("2020-06-01"), "17031", "2021-07-15") == "unknown" and limits(known_on("2020-12-31"), "17031", "2021-07-15") == (7.4, 7.4, 7.4)            # EPA announced the 7.4 psi in December 2020
    assert not T.e15_cautions(known_on("2026-12-20"), "MN", E.on_day(b, E.place_of(b, "27053"), JULY, "retail"), JULY)


# ---------------------------------------------------------------------------
# A year in pieces
# ---------------------------------------------------------------------------
MIXED = ("39049", "17031", "26163", "04013", "06029", "48453", "23031", "51161", "32003", "24510", "36001", "55079", "13121", "18019")


@pytest.mark.parametrize("year", [2024, 2026, 2027])
def test_the_pieces_of_a_year_match_a_walk_through_every_day(b, year):
    """The screen asks only for the days on which something may change. This checks that no such day is missing."""
    for fips in MIXED:
        place = E.place_of(b, fips, year)
        for level in K.LEVELS:
            pieces = E.stretches(b, place, year, level)
            assert pieces[0].start == date(year, 1, 1) and pieces[-1].end == date(year, 12, 31) and all(x.end + ONE == y.start for x, y in zip(pieces, pieces[1:]))
            for s in pieces:
                days = [s.start + k * ONE for k in range((s.end - s.start).days + 1)]
                assert {E.on_day(b, E.place_of(b, fips), d, level).signature for d in days} == {s.day.signature}, (fips, level, s.start)


def test_a_period_runs_until_the_limit_changes(b):
    look = lambda fips, d: (found := E.on_day(b, E.place_of(b, fips), d, "terminal").limits) and found[:2]
    for fips in MIXED:
        for start in (date(2026, 7, 1), date(2026, 12, 29), date(2027, 5, 20)):
            found = E.period(b, fips, start, "terminal")
            if found.end:
                assert look(fips, found.end) == look(fips, start) != look(fips, found.end + ONE), (fips, start)
                assert all(look(fips, start + k * ONE) == look(fips, start) for k in range((found.end - start).days))
            if found.start:
                assert look(fips, found.start) == look(fips, start) != look(fips, found.start - ONE), (fips, start)


# ---------------------------------------------------------------------------
# Areas and grades
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("year", [2018, 2026, 2027])
def test_every_county_is_in_one_area_with_its_own_limits(b, year):
    found = A.areas(b, year)
    counties = [f for a in found.values() for f in a.counties]
    assert len(counties) == len(set(counties)) == len(b.counties) == 3143 and all(b.counties[f].state == a.state for a in found.values() for f in a.counties)
    for a in found.values():
        for f in a.counties:
            for when in (date(year, 5, 15), date(year, 7, 15), date(year, 9, 20)):
                own = {E.on_day(b, p, when, "terminal").limits for p in A.parts(b, f, year)}
                shown = E.on_day(b, a.place, when, "terminal").limits
                assert shown in own if f in a.split else {shown} == own, (a.id, f, when)


def test_counties_that_a_rule_covers_in_part_are_marked(b):
    kern, sonoma = (A.find(b, f, 2027) for f in ("06029", "06097"))
    assert "06029" in kern.split and "06097" in sonoma.split and len(A.parts(b, "06029", 2027)) == 2 and len(A.parts(b, "39049", 2027)) == 1
    assert {limits_of.limits and limits_of.limits[E.E10].psi for limits_of in (E.on_day(b, p, day("2027-04-15"), "retail") for p in A.parts(b, "06029", 2027))} == {None, 7.2}


def test_an_area_is_found_by_its_id_or_by_a_county(b):
    assert A.find(b, "IL-chicago", 2027) is A.find(b, "17031", 2027) and A.find(b, "OH", 2027).name == "Ohio"
    with pytest.raises(ValueError, match="IL-chicago"):
        A.find(b, "IL", 2027)
    with pytest.raises(LookupError, match="no gasoline area"):
        A.find(b, "ON", 2027)


def test_counties_have_their_own_kind_of_name(b):
    name = lambda f: b.counties[f].long_name
    assert [name(f) for f in ("06029", "22071", "02020", "24510", "32510", "11001", "35013")] == ["Kern County", "Orleans Parish", "Anchorage", "Baltimore city", "Carson City", "District of Columbia", "Doña Ana County"]


def test_a_position_belongs_to_a_county():
    assert A.county_at(41.84, -87.68) == "17031" and A.county_at(29.76, -95.37) == "48201"
    assert A.county_at(40.67, -74.04)[:2] in ("34", "36")                       # New York Harbor lies in the water between two states
    with pytest.raises(LookupError, match="outside the 50 states"):
        A.county_at(51.9, 4.4)


def test_every_city_of_the_map_gets_the_rules_of_its_own_state(b):
    """Sarnia lies a mile from Michigan, and Ciudad Juárez across the river from El Paso. No foreign place may get a US rule."""
    def state(lon: float, lat: float) -> str | None:
        try:
            return b.counties[A.county_at(lat, lon)].state
        except LookupError:
            return None

    cities = json.loads((get_settings().geo_dir / "base" / "cities.geojson").read_text(encoding="utf-8"))["features"]
    want = {(c["properties"]["name"], *c["geometry"]["coordinates"]): c["properties"]["state"] if c["properties"]["country"] == "USA" else None for c in cities}
    assert {c: state(*c[1:]) for c in want} == want and len(want) > 800 and None in want.values()
    assert [state(*x) for x in ((-82.4, 42.9666), (-83.0364, 42.3149), (-106.4245, 31.6904), (-117.0382, 32.5149))] == [None] * 4             # Sarnia, Windsor, Juárez, Tijuana


def test_a_name_never_points_to_another_county(b):
    """Maryland and Virginia have a Washington County with other rules, and a part of Kansas City lies in Kansas."""
    label = lambda id_, year=2027: A.areas(b, year)[id_].label
    assert [label(x) for x in ("MD-washington", "VA-washington", "MD-philadelphia")] == ["Washington suburbs, MD", "Washington suburbs, VA", "Philadelphia suburbs, MD"]
    assert [label(x) for x in ("IN-chicago", "IL-st-louis", "IL-chicago", "NY-new-york", "WA")] == ["Chicago suburbs, IN", "St. Louis suburbs, IL", "Chicago, IL", "New York, NY", "Washington"]
    assert label("KS-kansas-city", 2018) == "Kansas City, KS" and label("TX-rest") == "Rest of Texas" and label("ME", 2027) == "Maine"
    assert (label("CA-los-angeles-and-imperial"), label("CA-los-angeles-and-imperial", 2026)) == ("Los Angeles and Imperial, CA", "Los Angeles, CA")      # in 2026 the two had different dates
    for year in range(2015, 2032):
        for a in A.areas(b, year).values():
            elsewhere = {b.counties[f].name for f in b.states[a.state]} - {b.counties[f].name for f in a.counties}
            assert a.name == "Houston" or elsewhere.isdisjoint(a.name.split(" and ")), (year, a.label)               # Houston County is far from Houston


def test_the_grade_of_an_area_meets_its_limits(b):
    """A supplier who makes the grade shown for an area may sell it there."""
    grades = A.grades(b)
    for area in A.areas(b, 2027).values():
        for when in ("2027-05-20", "2027-06-15", "2027-08-15"):
            found = E.on_day(b, area.place, day(when), "terminal")
            id_ = A.grade_of(b, area, found)
            if id_ is None:
                assert found.exempt or found.limits[E.E10].psi is None, (area.id, when)
            elif grades[id_].finished is None:
                assert id_ in (A.CARBOB_WINTER, A.AZRBOB_OTHER) and when == "2027-05-20", (area.id, when)
            else:
                assert grades[id_].finished <= found.limits[E.E10].psi and grades[id_].neat <= found.limits[E.BASE].psi, (area.id, when, id_)
    pick = lambda fips, when: A.grade_of(b, A.find(b, fips, int(when[:4])), E.on_day(b, E.place_of(b, fips), day(when), "terminal"))
    assert [pick(f, "2027-07-15") for f in ("39049", "17031", "06037", "04013", "48453", "02020")] == ["CBOB_90", "RBOB_74", "CARBOB_599", "AZRBOB_57", "CBOB_66_EAST_TEXAS", None]
    assert [pick("06037", "2027-01-15"), pick("04013", "2027-03-01"), pick("39049", "2027-01-15")] == [A.CARBOB_WINTER, A.AZRBOB_OTHER, A.WINTER]


# ---------------------------------------------------------------------------
# Can this blend be delivered?
# ---------------------------------------------------------------------------
def ask(b, fips: str, blend: Blend, when: str, level: str = "terminal") -> tuple[str, C.Check]:
    return C.joint(b, blend, b.counties[fips].state, A.parts(b, fips, day(when).year), day(when), level)


def test_ethanol_adds_a_range_to_the_pressure(b):
    """The file assumes 1.0 to 1.3 psi for a summer base and 0.5 to 1.0 psi for a winter base."""
    assert C.add_ethanol(b, 9.0, 10.0) == pytest.approx((10.0, 10.3)) and C.add_ethanol(b, 13.5, 10.0) == pytest.approx((14.0, 14.5))
    assert C.take_ethanol(b, 7.4, 10.0) == pytest.approx((6.1, 6.4)) and C.add_ethanol(b, 9.0, 0.0) == (9.0, 9.0) == C.take_ethanol(b, 9.0, 0.0)
    assert C.add_ethanol(b, 9.0, 5.0) == pytest.approx((9.0, 10.3))             # nobody publishes the effect of 5%. It lies between none and that of 10%
    for finished in (7.0, 7.4, 8.8, 10.0, 12.5, 14.5):
        low, high = C.take_ethanol(b, finished, 10.0)
        assert C.add_ethanol(b, low, 10.0)[1] == pytest.approx(finished) and C.add_ethanol(b, high, 10.0)[0] == pytest.approx(finished)


CBOB, RBOB = (lambda rvp=None, **kw: Blend("CBOB", rvp, **kw)), (lambda rvp=None, **kw: Blend("RBOB", rvp, **kw))
#: County, blend, day, where in the chain, the answer, and words from the reason.
DELIVERIES = [
    # Chicago takes reformulated gasoline: terminals from 1 May, stations from 1 June, both until 15 September
    ("17031", CBOB(8.8), "2027-04-30", "terminal", YES, ""), ("17031", CBOB(8.8), "2027-05-01", "terminal", NO, "reformulated"), ("17031", CBOB(8.8), "2027-05-31", "retail", YES, ""),
    ("17031", CBOB(8.8), "2027-06-01", "retail", NO, "reformulated"), ("17031", CBOB(8.8), "2027-09-15", "terminal", NO, "reformulated"), ("17031", CBOB(8.8), "2027-09-16", "terminal", YES, ""),
    ("17031", RBOB(), "2027-05-01", "terminal", YES, "7.4 psi"), ("17031", RBOB(7.5), "2027-05-01", "terminal", NO, "7.4 psi"), ("17031", CBOB(), "2027-05-01", "terminal", NO, "reformulated"),
    ("17031", CBOB(8.8), "2026-07-15", "terminal", YES, "10.0 psi"),            # EPA's waiver let ordinary gasoline in
    # Upstate New York: 9.0 psi after ethanol. Buckeye publishes 7.8 psi as the base for it
    ("36001", CBOB(7.8), "2027-07-01", "terminal", YES, "7.8 psi"), ("36001", CBOB(8.0), "2027-07-01", "terminal", UNKNOWN, "Only a test can tell"), ("36001", CBOB(9.0), "2027-07-01", "terminal", NO, "9.0 psi"),
    # Ohio: the ordinary federal limit
    ("39049", CBOB(9.0), "2027-07-01", "terminal", YES, "10.0 psi"), ("39049", CBOB(9.1), "2027-07-01", "terminal", NO, "9.0 psi"), ("39049", Blend("CONVENTIONAL", 10.0), "2027-07-01", "terminal", YES, "10.0 psi"),
    ("39049", CBOB(9.0, ethanol=0.0), "2027-07-01", "terminal", YES, "9.0 psi"), ("39049", CBOB(9.0, ethanol=5.0), "2027-07-01", "terminal", UNKNOWN, "9.0 psi"),
    ("39049", CBOB(), "2027-07-01", "terminal", UNKNOWN, "Give the vapor pressure"), ("39049", CBOB(9.0, ethanol=85.0), "2027-07-01", "terminal", UNKNOWN, "15% ethanol"),
    # 15% ethanol. The law of December 2026 helps where the state has no rule of its own
    ("39049", CBOB(9.0, ethanol=15.0), "2027-07-01", "terminal", YES, "10.0 psi"), ("51161", CBOB(9.0, ethanol=15.0), "2027-07-01", "terminal", NO, "Virginia"), ("12086", CBOB(9.0, ethanol=15.0), "2027-07-01", "terminal", UNKNOWN, "E15 is unknown"),
    # Phoenix: ordinary gasoline may enter until 15 January 2027
    ("04013", CBOB(13.5), "2026-12-29", "terminal", YES, "set aside on this date, so 14.5 psi"), ("04013", CBOB(13.5), "2027-01-15", "terminal", YES, "14.5 psi"), ("04013", CBOB(13.5), "2027-01-16", "terminal", NO, "Arizona's own recipe"),
    ("04013", Blend("AZRBOB", 7.8), "2027-01-20", "terminal", YES, "9.0 psi"), ("04013", Blend("AZRBOB", 5.7), "2027-07-01", "terminal", YES, "7.0 psi"), ("04013", Blend("AZRBOB", 5.7, ethanol=0.0), "2027-01-20", "terminal", NO, "ethanol"),
    # California takes its own recipe only
    ("06037", CBOB(5.0), "2027-07-01", "terminal", NO, "California"), ("06037", Blend("CARBOB", 5.99), "2027-07-01", "terminal", YES, "7.2 psi"), ("06037", Blend("CARBOB", 7.0), "2027-03-10", "terminal", YES, ""),
    ("06037", Blend("CARBOB", 7.0), "2027-03-10", "refinery", NO, "California"),
    # EPA set reformulated gasoline aside in three earlier years. One letter gave a pressure before ethanol, the others only "winter gasoline"
    ("51041", CBOB(11.5), "2018-09-12", "terminal", YES, "11.5 psi before ethanol"), ("51041", CBOB(11.6), "2018-09-12", "terminal", NO, "11.6 psi"), ("37119", CBOB(11.5), "2018-09-15", "terminal", YES, "before ethanol"),
    ("37119", Blend("CONVENTIONAL", 11.4), "2018-09-12", "terminal", YES, "10.4 to 10.9 psi"), ("17031", CBOB(11.5), "2020-05-10", "terminal", UNKNOWN, "winter gasoline"), ("17031", CBOB(9.0), "2020-05-20", "terminal", YES, ""),
    ("17031", CBOB(11.5), "2020-05-10", "refinery", NO, "reformulated"), ("48201", CBOB(9.0), "2017-09-05", "terminal", YES, ""),
    # Before 2021 a low pressure alone did not make ordinary gasoline reformulated, and the rule that lets the two swap in winter did not exist
    ("17031", CBOB(5.9), "2019-07-15", "terminal", UNKNOWN, "limit on emissions"), ("17031", CBOB(8.8), "2019-07-15", "terminal", NO, "limit on emissions"), ("17031", CBOB(9.0), "2019-01-15", "terminal", UNKNOWN, "does not have the rule"),
    ("17031", CBOB(9.0), "2021-01-15", "terminal", YES, ""), ("39049", CBOB(9.0), "2019-01-15", "terminal", YES, "9.0 psi"),
    # Maryland's table is the one of March 2025
    ("24023", CBOB(13.5), "2018-01-20", "terminal", UNKNOWN, "3 March 2025"),
    # A county with two sets of rules: southern Kern has a limit in April, the north has none
    ("06029", Blend("CARBOB", 8.0), "2027-04-15", "retail", UNKNOWN, "check the address"), ("06029", Blend("CARBOB", 5.99), "2027-04-15", "retail", YES, "7.2 psi"),
    # Outside summer the state's class counts. Most of them are not public, and the lowest one is 9.0 psi
    ("39049", CBOB(13.5), "2027-01-20", "terminal", UNKNOWN, "not public"), ("39049", CBOB(9.0), "2027-01-20", "terminal", YES, "9.0 psi"), ("24023", CBOB(13.5), "2027-01-20", "terminal", YES, "Maryland's own table"),
    # Minnesota asks for ethanol. Premium for some engines is exempt
    ("27053", CBOB(8.8, ethanol=0.0), "2027-07-01", "terminal", NO, "Minnesota"), ("27053", CBOB(8.8, ethanol=0.0, octane="PREMIUM"), "2027-07-01", "terminal", UNKNOWN, "Exempt"), ("27053", CBOB(8.8), "2027-07-01", "terminal", YES, ""),
    # Outside the federal rule
    ("02020", CBOB(9.0), "2027-07-01", "terminal", UNKNOWN, "do not reach Alaska"),
    # Sulfur: 80 ppm at the refinery gate, 95 ppm after it
    ("39049", CBOB(9.0, sulfur=95.0), "2027-07-01", "terminal", YES, ""), ("39049", CBOB(9.0, sulfur=95.1), "2027-07-01", "terminal", NO, "95 ppm"), ("39049", CBOB(9.0, sulfur=80.0), "2027-07-01", "refinery", YES, ""),
    ("39049", CBOB(9.0, sulfur=81.0), "2027-07-01", "refinery", NO, "80 ppm"),
]


@pytest.mark.parametrize("fips, blend, when, level, want, words", DELIVERIES)
def test_a_delivery_gets_the_right_answer_and_reason(b, fips, blend, when, level, want, words):
    answer, check = ask(b, fips, blend, when, level)
    assert (answer, words in check.text) == (want, True), check.text


def test_one_failed_check_makes_the_answer_no_and_every_check_names_its_rule(b):
    for area in A.areas(b, 2027).values():
        for blend in (CBOB(9.0), RBOB(7.4), CBOB(9.0, ethanol=15.0), CBOB(13.5, sulfur=90.0)):
            for when in ("2027-01-20", "2027-05-10", "2027-07-15"):
                checks = C.legal_checks(b, blend, area.state, area.place, day(when), "terminal")
                found = {c.answer for c in checks}
                want = NO if NO in found else UNKNOWN if UNKNOWN in found else YES
                answer, first = C.verdict(b, blend, area.state, area.place, day(when), "terminal")
                assert answer == want == first.answer and first in checks
                assert all(c.layer in ("federal", "state") and c.text and c.source_ids and set(c.source_ids) <= set(b.sources) for c in checks), (area.id, when)


def test_a_lower_pressure_never_loses_a_delivery(b):
    order = {YES: 0, UNKNOWN: 1, NO: 2}
    for area in A.areas(b, 2027).values():
        for kind in ("CBOB", "RBOB", "CARBOB", "AZRBOB"):
            for ethanol in (0.0, 10.0, 15.0):
                got = [order[C.verdict(b, Blend(kind, rvp / 10, ethanol=ethanol), area.state, area.place, JULY, "terminal")[0]] for rvp in range(50, 122, 4)]
                assert got == sorted(got), (area.id, kind, ethanol)


def test_the_pressure_that_a_fix_names_does_pass(b):
    for area in A.areas(b, 2027).values():
        for ethanol in (0.0, 10.0, 15.0):
            place, when = area.place, JULY
            checks = C.legal_checks(b, CBOB(13.0, ethanol=ethanol), area.state, place, when, "terminal")
            told = C.fixes(b, CBOB(13.0, ethanol=ethanol), area.state, place, when, "terminal", checks, [])
            named = [float(re.search(r"at or below ([\d.]+) psi", t)[1]) for t in told if "at or below" in t]
            kind = "CARBOB" if area.state == "CA" else "AZRBOB" if area.id == "AZ-phoenix" else "RBOB" if any("Ship RBOB" in t for t in told) else "CBOB"
            if named:
                after = C.legal_checks(b, Blend(kind, named[0], after_ethanol=False, ethanol=ethanol), area.state, place, when, "terminal")
                assert {c.answer for c in after if c.id in ("type", "pressure")} == {YES}, (area.id, ethanol, named, [c.text for c in after if c.answer != YES])


def test_the_year_ahead_matches_a_check_of_each_day(b):
    for fips, blend in (("17031", CBOB(8.8)), ("04013", CBOB(13.5)), ("06029", Blend("CARBOB", 8.0)), ("24023", CBOB(13.0)), ("51161", CBOB(9.0, ethanol=15.0))):
        state, first, last = b.counties[fips].state, date(2026, 12, 29), date(2027, 12, 27)
        found = C.spells(b, blend, state, {y: A.parts(b, fips, y) for y in (2026, 2027)}, first, last, "terminal")
        assert found[0].start == first and found[-1].end == last and all(x.end + ONE == y.start and x.answer != y.answer for x, y in zip(found, found[1:]))
        for s in found:
            assert {ask(b, fips, blend, (s.start + k * ONE).isoformat())[0] for k in range((s.end - s.start).days + 1)} == {s.answer}, (fips, s.start)


@pytest.mark.parametrize("blend, words", [(Blend("AVGAS"), "Unknown gasoline type"), (CBOB(0.0), "above 0"), (CBOB(25.0), "at most 20"), (CBOB(9.0, ethanol=99.0), "between 0 and 85"), (CBOB(9.0, sulfur=-1.0), "Sulfur"), (CBOB(9.0, octane="98"), "Unknown grade")])
def test_a_blend_that_cannot_exist_is_refused(blend, words):
    with pytest.raises(ValueError, match=words):
        C.validate(blend)


def test_the_tables_of_the_states_start_on_the_day_that_the_source_names(b):
    sources = b.raw["sources"]
    for state, since in C.TABLE_SINCE.items():
        about = " ".join(str(sources[id_].get(k)) for id_ in C.winter_table(b, state)["source_ids"] for k in ("date", "reference", "note"))
        assert f"{since:%B} {since.day}, {since.year}" in about or since.isoformat() in about, state
    assert set(C.TABLE_SINCE) == {s["state"] for s in b.raw["winter"]["state_schedules"] if s["steps"]}


# ---------------------------------------------------------------------------
# Pipelines: commercial practice
# ---------------------------------------------------------------------------
def test_every_published_schedule_is_used_and_no_other(b):
    """A schedule that no lane names would never reach the screen."""
    titles = {(p["id"], s["place"]) for p in b.raw["pipeline_specs"] for s in p["schedules"] or ()}
    assert {(x.pipeline, x.place) for x in L.LANES if x.place} == titles - {("BUCKEYE", x) for x in L.SUMMARIES} and {("BUCKEYE", x) for x in L.SUMMARIES} < titles
    buckeye = next(p for p in b.raw["pipeline_specs"] if p["id"] == "BUCKEYE")
    lines = {(x["line"], frozenset(x["codes"].split("/"))) for x in buckeye["line_details"]}
    assert {(line, frozenset(codes.split("/"))) for line, codes in [*L.OTHER_LINES, *((x.line, x.codes) for x in L.LANES if x.line)]} == lines and str(L.LINE_YEAR) in buckeye["line_details_note"]
    for x in L.LANES:
        assert any(x.reaches(a) for year in (2026, 2027) for a in A.areas(b, year).values()), x        # one served the states without the ethanol allowance, which ended in December 2026
        document = next(p for p in b.raw["pipeline_specs"] if p["id"] == x.pipeline)
        assert document["document_date"] and document["grades"] and set(x.states.split()) <= set(L.CROSSES[x.pipeline].split()) and L.in_file(document, x)
        assert x.codes is None or x.codes in {g["codes"] for g in document["grades"]}


def offers_of(b, fips: str, blend: Blend, when: str) -> dict[str, L.Offer]:
    area = A.find(b, fips, day(when).year)
    return {o.pipeline["id"]: o for o in L.offers(b, blend, area, day(when), E.on_day(b, area.place, day(when), "terminal"))}


def test_each_line_of_buckeye_has_its_own_limit_and_dates(b):
    """Detroit's grade must have 6.8 psi in 2027 although the law allows 7.0, and Maine keeps the lower spring limit through May."""
    said = lambda fips, when, blend: offers_of(b, fips, blend, when)["BUCKEYE"].answer
    assert [said("26163", "2027-07-15", CBOB(x)) for x in (6.8, 7.0)] == [YES, NO] and ask(b, "26163", CBOB(7.0), "2027-07-15")[0] == YES
    assert [said("23031", d, CBOB(7.8)) for d in ("2027-05-31", "2027-06-01")] == [NO, YES] and [said("36001", d, CBOB(7.8)) for d in ("2027-05-05", "2027-05-06")] == [NO, YES]
    assert [said("26031", d, CBOB(8.8)) for d in ("2027-03-20", "2027-03-21")] == [UNKNOWN, YES] and said("26031", "2027-03-15", CBOB(8.8, octane="PREMIUM")) == YES                 # premium turns first
    for x in (x for x in L.LANES if x.line):
        for premium in (False, True):
            found = L.legs(b, x, 2027, premium)
            assert found and all(leg.estimated and leg.start <= leg.end for leg in found) and all(p.end + ONE == q.start for p, q in zip(found, found[1:])) and found[-1].end <= date(2027, 9, 15), x


def test_a_grade_without_a_place_gives_no_clear_answer(b):
    """Explorer lists a 6.6 psi grade and names no place for it. East Texas is the reading of our researchers, so it cannot carry a yes or a no."""
    found = offers_of(b, "48453", CBOB(6.6), "2027-07-15")
    assert found["EXPLORER"].answer == UNKNOWN and "Explorer names no place for grade 30/40. That it serves this area is our reading." in found["EXPLORER"].text
    assert found["ONEOK"].answer == found["ENERGY_TRANSFER"].answer == YES and L.overall(list(found.values()))[1] == "The blend fits a published grade of ONEOK and Energy Transfer."


def test_colonial_and_west_shore_answer_from_their_own_lists(b):
    """Both lists name grades and no dates for 2027. They came out during the summer of 2026, so they count from the next one."""
    atlanta, houston = (offers_of(b, fips, CBOB(9.0), "2027-07-15")["COLONIAL"] for fips in ("13121", "48375"))
    assert atlanta.answer == YES and "grade A2/D2, which allows 9.0 psi before ethanol" in atlanta.text and L.NO_DATES in atlanta.text
    assert houston.answer == UNKNOWN and "no CBOB limit for this area" in houston.text                  # it loads in Texas
    assert offers_of(b, "34017", RBOB(7.4), "2027-07-15")["COLONIAL"].answer == YES and offers_of(b, "34017", RBOB(7.6), "2027-07-15")["COLONIAL"].answer == NO
    assert offers_of(b, "17031", RBOB(7.4), "2027-07-15")["WEST_SHORE"].answer == YES and offers_of(b, "55025", CBOB(9.2), "2027-07-15")["WEST_SHORE"].answer == NO
    summer = offers_of(b, "13121", CBOB(9.0), "2026-08-15")["COLONIAL"]
    assert summer.answer == UNKNOWN and "from the next summer" in summer.text
    for p in b.raw["pipeline_specs"]:
        assert "BARREL has not matched" not in L.about(p) and "winter.classes" not in L.about(p) and L.about(p), p["id"]


def test_a_document_that_changed_is_unknown_until_somebody_reads_it(b):
    """Somebody may rename a schedule in the file, or add a first document of a silent system. That must not break the screen, and it must not lead to a guess."""
    documents = copy.deepcopy(b.raw["pipeline_specs"])
    buckeye, wolverine = (next(p for p in documents if p["id"] == x) for x in ("BUCKEYE", "WOLVERINE"))
    buckeye["line_details"] = [{**x, "line": x["line"].replace("Eastern Products, New York", "New York line")} for x in buckeye["line_details"]]
    wolverine.update(status="published", document_date="2026-07-11")
    edited = K.Book(K.rule_file(), None)
    edited.raw = {**b.raw, "pipeline_specs": documents}
    for fips, document in (("36001", buckeye), ("26163", wolverine)):
        area = A.find(edited, fips, 2027)
        found = {o.pipeline["id"]: o for o in L.offers(edited, CBOB(7.8), area, JULY, E.on_day(edited, area.place, JULY, "terminal"))}
        assert (found[document["id"]].answer, found[document["id"]].text) == (UNKNOWN, L.NOT_MATCHED)
        assert N._pipeline(edited, area, document, 2027)["lines"] == []


def test_a_system_without_a_public_specification_stays_unknown(b):
    """The rules of the state say nothing about what an operator takes, so nothing is worked out from them."""
    silent = {p["id"] for p in b.raw["pipeline_specs"] if not p.get("grades")}
    assert {p["id"] for p in b.raw["pipeline_specs"]} - silent == {x.pipeline for x in L.LANES} and silent == {"WOLVERINE", "BADGER", "OLYMPIC"}         # a document that no lane reads would never reach the screen
    seen = set()
    for area in A.areas(b, 2027).values():
        found = E.on_day(b, area.place, JULY, "terminal")
        for o in L.offers(b, CBOB(5.0, sulfur=1.0), area, JULY, found):
            if o.pipeline["id"] in silent:
                seen.add(o.pipeline["id"])
                assert o.answer == UNKNOWN and o.text
    assert seen == silent & set(L.CROSSES)                                      # the file does not say where Badger runs


def test_a_pipeline_grade_never_changes_the_legal_answer(b):
    """Ohio on 20 April: no legal limit yet, but Buckeye already ships summer gasoline."""
    ohio, when = A.find(b, "OH", 2027), day("2027-04-20")
    buckeye = next(o for o in L.offers(b, CBOB(9.0), ohio, when, E.on_day(b, ohio.place, when, "terminal")) if o.pipeline["id"] == "BUCKEYE")
    winter = next(o for o in L.offers(b, CBOB(13.5), ohio, when, E.on_day(b, ohio.place, when, "terminal")) if o.pipeline["id"] == "BUCKEYE")
    assert winter.answer == NO and limits(b, "39049", when, "terminal") is None
    assert ask(b, "39049", CBOB(13.5), "2027-04-20")[0] == UNKNOWN and ask(b, "39049", CBOB(9.0), "2027-04-20")[0] == YES and buckeye.answer in (YES, NO)


def test_a_schedule_counts_only_for_its_year_and_after_its_date(b):
    for x in L.LANES:
        document = next(p for p in b.raw["pipeline_specs"] if p["id"] == x.pipeline)
        since = day(document["document_date"])
        for year in (2025, 2026, 2027, 2028):
            found = L.legs(b, x, year)
            assert all(leg.start <= leg.end and leg.start.year <= year for leg in found)
            assert not found or x.year == year or (x.year is None and all(leg.end >= since for leg in found)), (x, year)
    assert not L.legs(known_on("2020-01-01"), L.LANES[0], 2027)


def test_a_cycle_is_a_sixth_of_a_month():
    starts = [L._cycle_day(2026, n) for n in range(1, 73)]
    assert starts[0] == date(2026, 1, 1) and starts[6] == date(2026, 2, 1) and starts[66] == date(2026, 12, 1) and starts == sorted(set(starts))


def test_the_states_of_each_system_come_from_the_map_of_eia():
    """Kinder Morgan's document names no place in New Mexico or Texas. ONEOK's adds Arizona and Wyoming, which its line does not cross."""
    from shapely import STRtree
    from shapely.geometry import shape

    folder = get_settings().geo_dir
    read = lambda path: json.loads(path.read_text(encoding="utf-8"))["features"]
    states = read(folder / "base" / "us_states.geojson")
    shapes, names = [shape(s["geometry"]) for s in states], [s["properties"]["postal"] for s in states]
    tree = STRtree(shapes)
    systems = {"BUCKEYE": ("Buckeye Partners", ""), "COLONIAL": ("Colonial Pipeline Co", ""), "EXPLORER": ("Explorer Pipeline", ""), "ONEOK": ("Magellan Midstream Partners", ""), "KINDER_MORGAN_PACIFIC": ("Kinder Morgan", "SFPP|CALNEV"),
               "PRODUCTS_SE": ("Kinder Morgan", "Plantation"), "ENERGY_TRANSFER": ("Sunoco", ""), "WOLVERINE": ("Wolverine Pipeline Co", ""), "WEST_SHORE": ("West Shore Pipeline Co", ""), "OLYMPIC": ("Enbridge", "Olympic")}
    miles: dict[str, dict[str, float]] = {k: {} for k in systems}
    for f in read(folder / "infra" / "product_pipelines.geojson"):
        line, p = shape(f["geometry"]), f["properties"]
        for id_, (operator, name) in systems.items():
            if p["operator"] == operator and re.search(name, p["name"]):
                for i in tree.query(line):
                    miles[id_][names[i]] = miles[id_].get(names[i], 0.0) + line.intersection(shapes[i]).length * 60
    crossed = {k: {s for s, n in found.items() if n > 5} for k, found in miles.items()}
    crossed["ONEOK"] |= {"AZ", "WY"}
    crossed["KINDER_MORGAN_PACIFIC"] -= {"NM", "TX"}
    assert crossed == {k: set(v.split()) for k, v in L.CROSSES.items()}


# ---------------------------------------------------------------------------
# What the screen shows, on the real dataset
# ---------------------------------------------------------------------------
def cited(found: dict) -> set[str]:
    """Every source id anywhere in an answer."""
    out: set[str] = set()
    todo: list = [found]
    while todo:
        x = todo.pop()
        if isinstance(x, dict):
            out |= set(x.get("source_ids") or ())
            todo += x.values()
        elif isinstance(x, list):
            todo += x
    return out


@pytest.mark.data
@pytest.mark.parametrize("when, level", [("2026-12-29", "terminal"), ("2027-05-01", "terminal"), ("2027-05-01", "retail"), ("2027-07-15", "refinery"), ("2026-07-15", "retail"), ("2020-07-15", "terminal")])
def test_the_map_accounts_for_every_county_and_all_demand(repo, b, when, level):
    found = S.map_on(repo, day(when), level)
    rows = found["areas"]
    assert sorted(f for a in rows for f in a["counties"]) == sorted(b.counties)
    assert sum(c["areas"] for c in found["classes"]) == len(rows) and sum(c["share"]["value"] for c in found["classes"]) == pytest.approx(100, abs=0.05)
    assert all(c["unit"] == "psi" and (c["data_class"] is None) == (c["base"] is None) for c in found["classes"])
    assert [c["order"] for c in found["classes"]] == list(range(len(found["classes"]))) and {p["class_id"] for a in rows for p in a["periods"]} <= {c["id"] for c in found["classes"]}
    for a in rows:
        shown = a["periods"]
        assert shown[0]["start"] == date(day(when).year, 1, 1) and shown[-1]["end"] == date(day(when).year, 12, 31) and all(x["end"] + ONE == y["start"] for x, y in zip(shown, shown[1:]))
        assert next(p["class_id"] for p in shown if p["start"] <= day(when) <= p["end"]) == a["class_id"], a["id"]
        assert a["reason"] and (a["limits"] is None) == (a["class_id"] in ("none", "exempt"))
    assert {s["id"] for s in found["sources"]} >= {i for a in rows if a["rule"] for i in a["rule"]["source_ids"]}
    assert all(s["url"].startswith("http") and s["publisher"] and s["title"] for s in found["sources"])


@pytest.mark.data
def test_the_slider_agrees_with_the_map_of_each_day(repo):
    """The screen colours other days of the year from ``periods``. That must give the colours of a map for the day itself."""
    year = {a["id"]: a["periods"] for a in S.map_on(repo, date(2027, 1, 1))["areas"]}
    for when in ("2027-03-31", "2027-04-01", "2027-05-01", "2027-06-01", "2027-09-15", "2027-09-16", "2027-10-02", "2027-12-31"):
        now = {a["id"]: a["class_id"] for a in S.map_on(repo, day(when))["areas"]}
        assert now == {id_: next(p["class_id"] for p in shown if p["start"] <= day(when) <= p["end"]) for id_, shown in year.items()}, when


@pytest.mark.data
def test_the_map_says_what_changes_next(repo):
    today = S.map_on(repo, date(2026, 12, 29))
    phoenix = next(a for a in today["areas"] if a["id"] == "AZ-phoenix")
    assert today["next_change"]["date"] == date(2027, 1, 16) and today["next_change"]["areas"] == ["AZ-phoenix"]
    assert (phoenix["class_id"], phoenix["until"], phoenix["next"]["date"], phoenix["next"]["direction"]) == ("13.5/14.5", date(2027, 1, 15), date(2027, 1, 16), "tighter")
    assert {n["id"] for n in today["notices"]} == {"STATE_2026_15A", "E15_LAW"} and "Phoenix" in today["headline"]
    spring = S.map_on(repo, date(2027, 4, 30))
    assert spring["next_change"]["date"] == date(2027, 5, 1) and len(spring["next_change"]["areas"]) == 84
    assert spring["next_change"]["text"] == "The next change is on 1 May 2027, in 84 areas, all tighter."
    assert S.map_on(repo, date(2026, 7, 15))["next_change"]["text"].endswith("areas (68 looser and 1 unclear).")


@pytest.mark.data
def test_a_warning_stands_beside_the_limit(repo, b):
    warned = {p.id: p.warning for p in b.programs.values() if p.warning}
    assert len(warned) == 9
    for when in (date(2026, 7, 15), JULY):
        rows = {a["id"]: a for a in S.map_on(repo, when)["areas"]}
        for area in A.areas(b, when.year).values():
            here = [warned[c.program_id] for c in area.place.covers if c.program_id in warned and c.on(when)]
            now = rows[area.id]["limits"]
            if now and now["base"] == now["e10"]:                               # reformulated gasoline: no blend gets extra pressure, so a doubt about 15% ethanol changes nothing
                here = [w for w in here if w.startswith("Indiana")]
            if now and now["e15"]["psi"] is not None:                           # the state followed a waiver, so its limit for 15% ethanol is known after all
                here = [w for w in here if not w.startswith("E15")]
            assert rows[area.id]["warnings"] == list(dict.fromkeys(here)), area.id
    july = {a["id"]: a for a in S.map_on(repo, JULY)["areas"]}
    assert july["IL-chicago"]["warnings"] == july["MO-st-louis"]["warnings"] == [] and "must meet 7.4 psi" in july["IL-chicago"]["e15"]["text"] and july["IL-rest"]["warnings"]
    indiana = S.area_on(repo, "18019", JULY)
    assert any("does not enforce" in x for x in indiana["cautions"]) and next(r for r in indiana["rules"] if r["id"] == "IN_CLARK_FLOYD_78")["warning"]
    assert any("Indiana" in x for x in S.check_blend(repo, "18019", CBOB(7.8), JULY)["cautions"])
    waived = S.area_on(repo, "IL-chicago", date(2026, 7, 15))                   # one panel must not say "may reach 10.0 psi" and "is unknown" about the same blend
    assert "may reach 10.0 psi" in waived["e15"]["text"] and not any(x.startswith("E15") for x in waived["cautions"])


@pytest.mark.data
def test_the_calendar_keeps_refinery_terminal_and_station_dates_apart(repo, b):
    found = S.calendar(repo, 2027)
    rows = {a["id"]: a for a in found["areas"]}
    assert len(rows) == len(A.areas(b, 2027)) and found["year"] == 2027
    for a in rows.values():
        for level in K.LEVELS:
            shown = [x for x in a["bars"] if x["level"] == level]
            assert all(x["end"] < y["start"] for x, y in zip(shown, shown[1:])) and all(x["start"].year == x["end"].year == 2027 for x in shown), a["id"]
    starts = lambda id_: tuple((d := rows[id_]["summer"][f"{level}_start"]) and f"{d:%m-%d}" for level in K.LEVELS)
    assert starts("OH") == ("05-01", "05-01", "06-01") and starts("CA-los-angeles-and-imperial") == ("03-01", "04-01", "04-01") and rows["AK"]["summer"] is None
    assert starts("MI-detroit") == starts("AZ-phoenix") == (None, None, "06-01") and "a day that the rule does not give" in rows["MI-detroit"]["summer"]["text"]                 # these rules date stations only
    assert "Refineries and importers from 1 May 2027; terminals and filling stations from 1 June 2027." in rows["CA-central-coast"]["summer"]["text"]
    assert starts("MD-baltimore") == starts("MD-washington") == ("05-01", "05-01", "06-01")                 # Maryland repeats the federal limit a month later: that is no new season
    assert {x["level"] for x in rows["CA-los-angeles-and-imperial"]["bars"]} == set(K.LEVELS) and {x["level"] for x in rows["OH"]["bars"]} == {"terminal", "retail"}
    dates = found["dates"]
    assert {x["layer"] for x in dates} == {"federal", "state", "operator"} and all(x["data_class"] == ("ESTIMATED" if x["estimated"] else "REPORTED") for x in dates)
    assert {date(2027, 5, 1), date(2027, 6, 1)} <= {x["start"] for x in dates if x["everywhere"]} and all(x["start"].year == 2027 for x in dates)
    assert [w["id"] for w in found["waivers"]] == ["STATE_2026_15A"] and cited(found) <= {s["id"] for s in found["sources"]} | cited({"n": found["notices"]})
    turn = {t["date"]: t for t in found["turns"]["terminal"]}
    assert len(turn[date(2027, 5, 1)]["tighter"]) == 84 and not turn[date(2027, 5, 1)]["looser"] and len(turn[date(2027, 9, 16)]["looser"]) > 60


@pytest.mark.data
@pytest.mark.parametrize("year", [2019, 2026, 2027])
def test_the_season_on_the_calendar_matches_a_walk_through_the_days(repo, b, year):
    """The season is the one in the text of the rules, so the waivers of 2026 and the states' answers to them do not move it."""
    plain = K.Book(K.rule_file(), None)
    plain._answers = {id_: [] for id_ in plain._answers}
    rows, july = {a["id"]: a["summer"] for a in S.calendar(repo, year)["areas"]}, date(year, 7, 15)
    for area in A.areas(b, year).values():
        place = E.make_place(plain, area.place.exempt, area.place.covers, ())
        for level in K.LEVELS:
            look = lambda d: E.on_day(plain, place, d, level)
            same = lambda d: T.class_of(look(d))[0] == T.class_of(look(july))[0]
            first = last = july
            while same(first - ONE) and first.year == year:
                first -= ONE
            while same(last + ONE) and last.year == year:
                last += ONE
            if look(july).limits is None:
                assert rows[area.id] is None
                continue
            open_ = any(r.open_point == "lead" for r in look(first - ONE).rulings)
            assert rows[area.id][f"{level}_start"] == (None if open_ else first) and (level != "retail" or rows[area.id]["end"] == last), (area.id, level)
    if year == 2026:
        assert rows["ME"]["class_id"] == "9/9" and rows["ME"]["retail_start"] == date(2026, 5, 1) and rows["RI"]["end"] == date(2026, 9, 15)


@pytest.mark.data
def test_no_text_says_that_winter_has_no_limit(repo):
    """Outside the federal season the states' own classes hold, up to 15 psi and more. A few states publish theirs."""
    found = S.map_on(repo, date(2026, 12, 29))
    rows = {a["id"]: a for a in found["areas"]}
    assert "no summer limit on vapor pressure" in found["headline"] and next(c["label"] for c in found["classes"] if c["id"] == "none") == "No summer limit on this date"
    assert "Maryland's own table for December: 15.0 psi, or 16.0 psi with 10% ethanol." in rows["MD-rest"]["reason"] and "ASTM D4814" in rows["OH"]["reason"]
    assert next(a for a in S.map_on(repo, JULY)["areas"] if a["id"] == "OH")["next"]["text"] == "From 16 September 2027: no summer limit."
    assert "no table" not in rows["MD-rest"]["reason"] and "ASTM D4814" in next(a for a in S.map_on(repo, date(2018, 12, 29))["areas"] if a["id"] == "MD-rest")["reason"]


@pytest.mark.data
def test_the_map_warns_where_older_areas_were_not_mapped(repo, b):
    text = next(u["why"] for u in b.raw["unknowns"] if u["topic"].startswith("Older federal 7.8"))
    assert all(b.state_name(s) in text for s in T.NOT_MAPPED)
    warned = lambda when: {a["state"] for a in S.map_on(repo, day(when))["areas"] if any("has not mapped" in w for w in a["warnings"])}
    assert warned("2018-07-15") == T.NOT_MAPPED - {"DC", "CA"} and not warned("2021-07-15") and not warned("2018-01-15")          # these two had stricter rules everywhere
    assert any("has not mapped" in x for x in S.check_blend(repo, "40109", CBOB(9.0), date(2018, 7, 15))["cautions"])


@pytest.mark.data
def test_the_areas_that_change_between_two_dates(repo):
    found = S.changes(repo, date(2027, 4, 30), date(2027, 5, 1))
    assert len(found["areas"]) == 84 and {a["direction"] for a in found["areas"]} == {"tighter"}
    assert found["shares"]["tighter"]["value"] + found["unchanged"]["value"] == pytest.approx(100, abs=0.05)
    phoenix = S.changes(repo, date(2027, 1, 15), date(2027, 1, 16))
    assert [(a["id"], a["direction"], a["before"]["class_id"], a["after"]["class_id"]) for a in phoenix["areas"]] == [("AZ-phoenix", "tighter", "13.5/14.5", "9/9")]
    law = S.changes(repo, date(2025, 7, 15), JULY)                              # the law moves the limit for 10 to 15% ethanol only
    assert all(a["direction"] == "same" or a["id"].startswith("KY") for a in law["areas"]) and any(a["e15_direction"] != "same" for a in law["areas"])
    with pytest.raises(ValueError, match="later than the first"):
        S.changes(repo, JULY, JULY)


@pytest.mark.data
def test_the_number_of_grades_and_the_demand_behind_them(repo):
    found = S.fragmentation(repo, 2027)
    july = {r["id"]: next(p for p in r["periods"] if p["start"] <= JULY <= p["end"]) for r in found["regions"]}
    assert {r: p["count"] for r, p in july.items()} == {"US": 9, "P1": 3, "P2": 4, "P3": 5, "P4": 3, "P5": 4} and not any(p["at_least"] for p in july.values())
    assert {g["id"]: g["share"]["value"] for g in july["US"]["grades"]}["CBOB_90"] == pytest.approx(56.1, abs=0.2)
    classes = {g["id"]: (g["neat_class"], g["finished_class"]) for g in found["grades"]}
    assert classes["CBOB_90"] == ("REPORTED", "REPORTED") and classes["RBOB_74"] == ("ESTIMATED", "REPORTED") and classes["WINTER"] == ("UNAVAILABLE", "UNAVAILABLE")        # 6.4 psi is EPA's round figure
    for r in found["regions"]:
        assert r["periods"][0]["start"] == date(2027, 1, 1) and r["periods"][-1]["end"] == date(2027, 12, 31) and all(x["end"] + ONE == y["start"] for x, y in zip(r["periods"], r["periods"][1:]))
        for p in r["periods"]:
            assert sum(g["share"]["value"] for g in p["grades"]) + p["unknown"]["value"] + p["outside"]["value"] == pytest.approx(100, abs=0.5) and p["at_least"] == (p["unknown"]["value"] > 0)
            assert all(g["share"]["data_class"] == "ESTIMATED" for g in p["grades"])
    assert {(h["year"], h["region"]): h["count"] for h in found["history"]}[2027, "P3"] == 5 and all(set(range(2021, 2028)) == {h["year"] for h in found["history"] if h["region"] == r} for r in ("US", *PADDS))
    waived = S.fragmentation(repo, 2026)                                        # EPA's waivers put most of the country on one pool
    now = {r["id"]: next(p for p in r["periods"] if p["start"] <= date(2026, 7, 15) <= p["end"]) for r in waived["regions"]}
    assert now["P2"]["count"] == now["P3"]["count"] == 1 and now["US"]["count"] < july["US"]["count"]


@pytest.mark.data
def test_demand_is_the_figure_of_each_state(repo, b):
    use, table = A.demand(repo, b), repo.table("state_demand")
    rows = table[(table["product"] == "GASOLINE") & (table["sector"] == "TOTAL") & (table["year"] == use.year)].set_index("state")["kbd"]
    for state, counties in b.states.items():
        assert sum(use.counties[f] for f in counties) == pytest.approx(rows[state])
    assert use.total == pytest.approx(rows.sum()) and len(rows) == 51


@pytest.mark.data
def test_an_area_shows_its_layers_apart(repo):
    found = S.area_on(repo, "17031", date(2027, 5, 10))
    assert (found["id"], found["label"], found["padd"]) == ("IL-chicago", "Chicago, IL", "P2")
    assert [(t["level"], t["class_id"]) for t in found["today"]] == [("refinery", "7.4/7.4"), ("terminal", "7.4/7.4"), ("retail", "none")]
    assert {r["layer"] for r in found["rules"]} == {"federal", "state"} and next(r for r in found["rules"] if r["id"] == "TIER_3")["kind"] == "sulfur"
    pipes = {p["id"]: p for p in found["pipelines"]}
    assert pipes["BUCKEYE"]["public"] and pipes["BUCKEYE"]["lines"] and not pipes["WOLVERINE"]["public"] and not pipes["WOLVERINE"]["lines"] and pipes["WOLVERINE"]["text"]
    assert all(bool(x["steps"]) != bool(x["note"]) for p in pipes.values() for x in p["lines"]) and {x["note"] for x in pipes["EXPLORER"]["lines"]} == {"The published dates are for 2026 only."}
    assert cited(found) <= {s["id"] for s in found["sources"]} | cited({"n": found["notices"]}) and all(s["quote"] for s in found["sources"] if s["id"] == "ECFR_1090_215")
    assert found["split_note"].startswith("The rule covers only a part of Grundy County and Kendall County.") and S.area_on(repo, "OH", JULY)["split_note"] is None


@pytest.mark.data
def test_an_earlier_local_rule_does_not_borrow_the_name_of_another_region(repo):
    """Pittsburgh needed a CBOB as low as that of East Texas until 2019, and Kansas City one like Detroit's until 2021."""
    rows = {a["id"]: a["grade"] for a in S.map_on(repo, date(2018, 7, 15))["areas"]}
    assert {rows[x]["name"] for x in ("KS-kansas-city", "MO-kansas-city")} == {"CBOB with 7.0 psi before ethanol"} and rows["MI-detroit"]["name"] == "Detroit CBOB"
    pittsburgh = S.area_on(repo, "42003", date(2018, 7, 15))["grade"]
    assert (pittsburgh["name"], pittsburgh["neat"], pittsburgh["operator_grades"]) == ("CBOB with 6.6 psi before ethanol", 6.6, None) and "rule of its own" in pittsburgh["text"]
    codes = lambda area: S.area_on(repo, area, JULY)["grade"]["operator_grades"]                # only pipelines that cross the state
    assert codes("NY-new-york") == "Buckeye 532/535; Energy Transfer 87RB74" and codes("NV-reno").startswith("Kinder Morgan") and codes("FL") is codes("UT-salt-lake-city") is None
    assert any("Pittsburgh" in x for x in S.fragmentation(repo, 2018)["limitations"]) and not any("Pittsburgh" in x for x in S.fragmentation(repo, 2027)["limitations"])


@pytest.mark.data
def test_a_rule_for_the_rest_of_a_state_is_not_shown_as_the_rule_here(repo):
    """Arizona and Maryland follow EPA on ethanol blends outside Phoenix and outside the reformulated counties. Inside them no blend gets extra pressure in summer."""
    lines = lambda area, when=JULY: {r["id"]: r["text"] for r in S.area_on(repo, area, when)["rules"]}
    assert "BLENDS_AZ" in lines("AZ-rest") and "BLENDS_AZ" not in lines("AZ-phoenix") and "BLENDS_MD" in lines("MD-rest") and "BLENDS_MD" not in lines("MD-baltimore")
    assert lines("PA-philadelphia")["BLENDS_PA"].startswith("In summer a stricter rule holds in this area") and lines("PA-rest")["BLENDS_PA"].startswith("The state takes EPA's range")
    phoenix = lambda when: lines("AZ-phoenix", day(when))["AZ_CBG"]
    assert "set aside for now too" in phoenix("2026-12-29") and "set aside" not in phoenix("2027-01-16")                    # the delivery check lets gasoline without ethanol in under the waiver


@pytest.mark.data
def test_what_came_out_later_does_not_move_a_view_of_the_past(repo, monkeypatch):
    """Change every later waiver, state answer and pipeline document. Nothing in a view of the day before may move, and no text of the file may name a later day."""
    def answers(cut: str, when: str) -> list:
        then = repo.view(cut)
        return [S.map_on(then, day(when)), S.calendar(then, day(when).year), *(x for f in ("17031", "04013", "18019", "13121", "27053", "24510") for x in (S.area_on(then, f, day(when)), S.check_blend(then, f, CBOB(9.0, ethanol=15.0), day(when))))]

    def texts(x) -> list[str]:
        return [x] if isinstance(x, str) else [t for v in (x.values() if isinstance(x, dict) else x) for t in texts(v)] if isinstance(x, (dict, list, tuple)) else []

    file, places = K.rule_file(), json.loads(K.COUNTIES.read_text(encoding="utf-8"))
    with (get_settings().reference_dir / "gasoline_spec_areas.csv").open(encoding="utf-8", newline="") as f:
        rows = list(K.csv.DictReader(f))
    for cut, when in (("2024-08-05", "2024-08-06"), ("2026-03-01", "2027-07-15")):
        real, raw = answers(cut, when), copy.deepcopy(file.raw)
        for w in raw["waivers"]:
            if w["issued"] > cut:
                w.update(name="WRONG", notes="WRONG", states=["US48"], county_fips=None, start="2015-01-01", end="2031-12-31", overrides=[{**o, "rvp_max_psi": 3.3, "rvp_max_psi_e10": 3.4, "rvp_max_psi_e15": 3.5} for o in w["overrides"]])
        for s, a in zip(raw["state_responses"], file.answers):
            if file.answer_known(a) > day(cut):
                s.update(response="LIFTED", rvp_max_psi=3.3, rvp_max_psi_e10=3.4, rvp_max_psi_e15=3.5, notes="WRONG")
        for p in raw["pipeline_specs"]:
            if (p["document_date"] or "") > cut:
                p.update(notes="WRONG", limits={**p["limits"], "sulfur_max_ppm": 1.0})
        wrong = K.RuleFile(raw, rows, places)
        monkeypatch.setattr(K, "rule_file", lambda: wrong)
        assert answers(cut, when) == real, cut
        monkeypatch.undo()
        for text in texts([{k: v for k, v in x.items() if k not in ("sources", "limitations", "method")} for x in real]):
            named = K.days_named(re.sub(r"\d{1,2} [A-Z][a-z]+ 20\d\d|[Ii]n 20\d\d the summer|for 20\d\d only", "", text))              # the module writes its own dates with the day first: the ends of seasons
            assert all(d <= day(cut) for d in named) and "new law" not in text, text


@pytest.mark.data
def test_a_check_brings_everything_that_the_screen_needs(repo):
    found = S.check_blend(repo, "17031", CBOB(8.8), date(2027, 5, 3))
    assert (found["answer"], found["area"]["id"], found["area"]["label"]) == ("no", "IL-chicago", "Cook County, IL")
    assert found["headline"] == "No. Regular CBOB (8.8 psi before ethanol, blended with 10% ethanol) may not be delivered to Cook County, IL on 3 May 2027."
    assert [x["id"] for x in found["layers"]] == ["federal", "state", "chain", "commercial"] and [x["answer"] for x in found["chain"]] == ["no", "no", "yes"]
    assert found["holds"]["until"] == date(2027, 9, 15) and found["holds"]["next"] == "yes" and found["windows"][0]["start"] == date(2027, 5, 3)
    assert found["fixes"][0] == "Ship RBOB instead." and found["limit"]["psi"] == 7.4 and found["pressure"]["after"] == {"low": 9.8, "high": 10.1}
    assert found["rule"]["rule_id"] == "RFG_MANDATORY" and set(found["rule"]["source_ids"]) <= {s["id"] for s in found["sources"]}
    us = found["elsewhere"]["regions"][0]
    assert us["id"] == "US" and us["yes"] + us["no"] + us["unknown"] == pytest.approx(100, abs=0.2) and found["elsewhere"]["areas"][0]["share"]["value"] >= found["elsewhere"]["areas"][-1]["share"]["value"]
    e15 = S.check_blend(repo, "51161", CBOB(9.0, ethanol=15.0), JULY)
    assert e15["answer"] == "no" and any("open legal question" in c for c in e15["cautions"])


@pytest.mark.data
def test_a_view_of_the_past_shows_what_was_known(repo):
    old = repo.view("2026-12-20")
    ids = lambda r, d: {n["id"] for n in S.map_on(r, d)["notices"]}
    assert "E15_LAW" not in ids(old, JULY) and "E15_LAW" in ids(repo, JULY)
    assert S.map_on(old)["date"] == date(2026, 12, 20) and S.map_on(repo)["date"] == date(2026, 12, 29) and S.options(old)["date"] == date(2026, 12, 20)
    phoenix = lambda r: next(a["class_id"] for a in S.map_on(r, date(2027, 1, 10))["areas"] if a["id"] == "AZ-phoenix")
    assert (phoenix(old), phoenix(repo)) == ("9/9", "13.5/14.5")
    assert S.calendar(old, 2027)["watch"] == [] and S.calendar(repo, 2027)["watch"]
    past = S.fragmentation(repo.view("2019-07-15"), 2019)
    assert past["demand_year"] < 2019 and past["demand_year"] < S.fragmentation(repo, 2019)["demand_year"]


@pytest.mark.data
@pytest.mark.parametrize("call, words", [(lambda r: S.map_on(r, date(2014, 7, 1)), "cover 1 January 2015"), (lambda r: S.map_on(r, date(2040, 7, 1)), "Choose a date"), (lambda r: S.map_on(r, JULY, "ship"), "Unknown level"),
                                         (lambda r: S.calendar(r, 1999), "Choose a year"), (lambda r: S.area_on(r, "TX", JULY), "more than one gasoline area")])
def test_a_question_outside_the_file_is_refused(repo, call, words):
    with pytest.raises(ValueError, match=words):
        call(repo)


def test_nothing_reads_the_clock():
    """Every answer is a function of the date asked for, so a replay and a test always see the same."""
    folder = get_settings().reference_dir.parents[1] / "backend" / "barrel"
    files = [*(folder / "analytics").glob("specs*.py"), folder / "api" / "routers" / "specs.py"]
    assert len(files) == 10
    for f in files:
        assert not re.search(r"\b(today|now|utcnow|time)\(|import time|datetime\b(?! import date)", f.read_text(encoding="utf-8")), f.name


# ---------------------------------------------------------------------------
# The question of the scenario tools
# ---------------------------------------------------------------------------
@pytest.fixture
def empty(make_repo):
    """A dataset without state demand. The rules do not need it."""
    return make_repo({("W", "stocks_ending", "GASOLINE", "US"): pd.Series([230.0], index=pd.to_datetime(["2026-12-18"]))})


def test_the_scenario_tools_get_the_same_answer(empty):
    land = lambda grade, lat, lon, when, rvp=None: S.delivery_check(empty, grade=grade, place="Somewhere", lat=lat, lon=lon, on=day(when), rvp_psi=rvp)
    chicago = land("CBOB", 41.84, -87.68, "2027-05-03", 8.8)
    assert (chicago["status"], chicago["date"]) == ("failed", "2027-09-15") and "reformulated" in chicago["text"] and chicago["rule"].startswith("Reformulated gasoline")
    tampa = land("CBOB", 27.95, -82.46, "2027-07-03", 9.0)
    assert (tampa["status"], tampa["date"], tampa["rule"]) == ("passed", "2027-09-15", "Federal 9.0 psi summer gasoline") and "This limit holds until 15 September 2027." in tampa["text"]
    assert land("RBOB", 40.67, -74.04, "2027-07-03")["status"] == "passed"     # New York Harbor
    phoenix = land("CBOB", 33.45, -112.07, "2027-01-16", 13.5)
    assert phoenix["status"] == "failed" and phoenix["text"].endswith("may still be sold until they are used up.")
    winter = land("CBOB", 27.95, -82.46, "2027-01-03")
    assert winter["status"] == "not_checked" and winter["text"].startswith("No clear answer.")
    iowa = land("CBOB", 41.59, -93.62, "2027-07-03", 9.0)                       # the file warns about the state's own text, and about 15% ethanol in Florida, which is not the question here
    assert iowa["status"] == "passed" and iowa["text"].endswith("Check with the state before summer 2027.") and "E15" not in tampa["text"]


@pytest.mark.parametrize("change, words", [({"lat": 51.9, "lon": 4.4}, "outside the 50 states"), ({"lat": 42.9666, "lon": -82.4}, "outside the 50 states"),
                                           ({"grade": "ULSD"}, "do not cover ULSD"), ({"on": date(2050, 1, 1)}, "only")])
def test_the_scenario_tools_hear_when_no_rule_applies(empty, change, words):
    with pytest.raises(LookupError, match=words):
        S.delivery_check(empty, **{"grade": "CBOB", "place": "Chicago", "lat": 41.84, "lon": -87.68, "on": JULY, **change})
