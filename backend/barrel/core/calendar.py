"""EIA reporting calendar: week endings, release times and point-in-time rules.

Weekly data (WPSR)
    Weeks end on Friday. Release is normally the following Wednesday at 10:30 a.m.
    Eastern. When a federal holiday falls on Monday, Tuesday or Wednesday of the
    release week, the release normally moves to Thursday. EIA publishes the actual
    holiday schedule; ``data/reference/release_calendar.json`` holds the dates from
    EIA's pages and always overrides the rule.

Monthly data (PSM)
    Released near the last business day of the second month after the data month.

How well a release time is known differs from row to row. ``BASIS`` says it in the words that a reader sees.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from ..config import get_settings

EASTERN = ZoneInfo("America/New_York")
WPSR_TIME = time(10, 30)
WPSR_HOLIDAY_TIME = time(12, 0)       # EIA's schedule for every week that a holiday moves
RETAIL_TIME = time(10, 0)
DAILY_LAG, DAILY_TIME = 3, time(13, 0)       # spot prices reach EIA's site a few business days later
OUTLOOK_LAG = timedelta(days=16)             # EIA's outlook first estimates a month between the 6th and the 12th of the next one. A few days more, to be safe


# ---------------------------------------------------------------------------
# Federal holidays (observed dates)
# ---------------------------------------------------------------------------
def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    first = date(year, month, 1)
    return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))


def _last_weekday(year: int, month: int, weekday: int) -> date:
    nxt = date(year + month // 12, month % 12 + 1, 1)
    last = nxt - timedelta(days=1)
    return last - timedelta(days=(last.weekday() - weekday) % 7)


def _observed(d: date) -> date:
    if d.weekday() == 5:
        return d - timedelta(days=1)
    if d.weekday() == 6:
        return d + timedelta(days=1)
    return d


@lru_cache(maxsize=128)
def federal_holidays(year: int) -> frozenset[date]:
    days = {
        _observed(date(year, 1, 1)),
        _nth_weekday(year, 1, 0, 3),      # Martin Luther King Jr. Day
        _nth_weekday(year, 2, 0, 3),      # Washington's Birthday
        _last_weekday(year, 5, 0),        # Memorial Day
        _observed(date(year, 7, 4)),
        _nth_weekday(year, 9, 0, 1),      # Labor Day
        _nth_weekday(year, 10, 0, 2),     # Columbus Day
        _observed(date(year, 11, 11)),
        _nth_weekday(year, 11, 3, 4),     # Thanksgiving
        _observed(date(year, 12, 25)),
    }
    if year >= 2021:
        days.add(_observed(date(year, 6, 19)))
    # New Year's Day of the following year can be observed on 31 December.
    nyd = _observed(date(year + 1, 1, 1))
    if nyd.year == year:
        days.add(nyd)
    return frozenset(days)


def is_business_day(d: date) -> bool:
    return d.weekday() < 5 and d not in federal_holidays(d.year)


# ---------------------------------------------------------------------------
# Release dates
# ---------------------------------------------------------------------------
#: How a release time is known, in the words that a reader sees.
BASIS = {
    "confirmed": "date and time from EIA",
    "hour_assumed": "date from EIA, hour assumed",
    "latest": "latest possible time, may have been earlier",
    "news": "date from news reports, hour assumed",
    "rule": "by EIA's usual schedule",
}
#: The marks of the saved calendar, in its column ``time_basis``. EIA states its standard release time too.
_MARKS = {"stated": "confirmed", "standard": "confirmed", "assumed": "hour_assumed", "upper_bound": "latest"}


@dataclass(frozen=True)
class Release:
    """When an observation became public, and how that is known: a key of ``BASIS``."""

    at: datetime
    basis: str


@lru_cache(maxsize=1)
def _confirmed() -> dict[str, Release]:
    """Saved release times. The key is a Friday (weekly report), a Monday (retail prices) or a month."""
    path = get_settings().reference_dir / "release_calendar.json"
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    names = {"wpsr": "week_ending", "retail": "monday", "psm": "month"}
    basis = lambda row: "news" if row.get("basis") == "assumption" else _MARKS[row["time_basis"]]
    return {row[name]: Release(datetime.fromisoformat(row["release_at"]), basis(row)) for part, name in names.items() for row in payload.get(part, [])}


def wpsr_release(week_ending: date) -> Release:
    """Public release time of the weekly report covering the week ending on ``week_ending``."""
    week_ending = pd.Timestamp(week_ending).date()
    saved = _confirmed().get(week_ending.isoformat())
    if saved:
        return saved
    days = [week_ending + timedelta(days=n) for n in (3, 4, 5)]      # Monday to Wednesday
    holidays = [d for d in days if d in federal_holidays(d.year)]
    if not holidays:
        return Release(datetime.combine(days[2], WPSR_TIME, tzinfo=EASTERN), "rule")
    # Since 2012 EIA has waited until Friday when Christmas or New Year's Day falls on Tuesday or Wednesday.
    friday = any(d.weekday() in (1, 2) and (d.month, d.day) in {(12, 25), (1, 1)} for d in holidays)
    day = week_ending + timedelta(days=7 if friday else 6)
    while not is_business_day(day):
        day += timedelta(days=1)
    return Release(datetime.combine(day, WPSR_HOLIDAY_TIME, tzinfo=EASTERN), "rule")


def retail_release(monday: date) -> Release:
    """Retail prices are a Monday survey. EIA publishes them on Tuesday, or on Wednesday after a Monday holiday."""
    monday = pd.Timestamp(monday).date()
    saved = _confirmed().get(monday.isoformat())
    if saved:
        return saved
    day = monday + timedelta(days=1 if is_business_day(monday) else 2)
    while not is_business_day(day):
        day += timedelta(days=1)
    return Release(datetime.combine(day, RETAIL_TIME, tzinfo=EASTERN), "rule")


def psm_release(month_end: date) -> Release:
    """Public release of the Petroleum Supply Monthly for a data month."""
    d = pd.Timestamp(month_end).date()
    saved = _confirmed().get(f"{d:%Y-%m}")
    if saved:
        return saved
    month = d.month + 2
    year = d.year + (month - 1) // 12
    month = (month - 1) % 12 + 1
    last = date(year + month // 12, month % 12 + 1, 1) - timedelta(days=1)
    while not is_business_day(last):
        last -= timedelta(days=1)
    return Release(datetime.combine(last, time(12, 0), tzinfo=EASTERN), "rule")


def pmm_release(month_end: date) -> Release:
    """Prices at the lease come out with EIA's monthly report on marketing, on the first business day after the supply report."""
    supply = psm_release(month_end)
    day = supply.at.date() + timedelta(days=1)
    while not is_business_day(day):
        day += timedelta(days=1)
    return Release(datetime.combine(day, supply.at.time(), tzinfo=EASTERN), "rule")


def schedule_of(key: str) -> str:
    """The release rule of a series, for :func:`release_for`. It is the frequency, except where EIA publishes the series in another report."""
    return "PMM" if key.startswith("M.price_first_purchase.") else key[0]


def release_for(freq: str, period: date) -> Release:
    """Release time for an observation of the given frequency, or of a rule from :func:`schedule_of`."""
    if freq == "W":
        return retail_release(period) if pd.Timestamp(period).weekday() == 0 else wpsr_release(period)
    if freq == "M":
        return psm_release(period)
    if freq == "PMM":
        return pmm_release(period)
    if freq != "D":
        raise ValueError(f"No release rule for frequency {freq!r}.")
    d = pd.Timestamp(period).date()
    steps = 0
    while steps < DAILY_LAG:
        d += timedelta(days=1)
        steps += is_business_day(d)
    return Release(datetime.combine(d, DAILY_TIME, tzinfo=EASTERN), "rule")


def release_times(freq: str, periods: pd.DatetimeIndex) -> np.ndarray:
    """Release times of many periods, in seconds since 1970. The same rules as :func:`release_for`.

    Daily prices have thousands of dates, so they are calculated together.
    """
    if freq != "D" or not len(periods):
        return np.array([release_for(freq, p.date()).at.timestamp() for p in periods], dtype=float)
    holidays = [d for year in range(periods.min().year, periods.max().year + 2) for d in federal_holidays(year)]
    # From a day off, count from the business day before it.
    days = np.busday_offset(periods.to_numpy(dtype="datetime64[D]"), DAILY_LAG, roll="backward", holidays=np.array(holidays, dtype="datetime64[D]"))
    at = pd.DatetimeIndex(days) + pd.Timedelta(hours=DAILY_TIME.hour, minutes=DAILY_TIME.minute)
    return at.tz_localize(EASTERN).as_unit("ns").asi8 / 1e9


def latest_known(freq: str, as_of: datetime | date, periods: pd.DatetimeIndex) -> pd.Timestamp | None:
    """Most recent period whose release time is at or before ``as_of``."""
    if isinstance(as_of, date) and not isinstance(as_of, datetime):
        as_of = datetime.combine(as_of, time(23, 59), tzinfo=EASTERN)
    if as_of.tzinfo is None:
        as_of = as_of.replace(tzinfo=EASTERN)
    for p in reversed(periods):
        if release_for(freq, p.date()).at <= as_of:
            return p
    return None


# ---------------------------------------------------------------------------
# Week alignment for seasonal comparison
# ---------------------------------------------------------------------------
def season_week(index: pd.DatetimeIndex) -> np.ndarray:
    """Week-of-year position from 1 to 52, based on day of year.

    ISO week numbers jump at year ends and create a week 53 every five or six
    years. Seasonal statistics need a stable position, so each week ending is
    mapped by day of year (ignoring 29 February) into 52 equal seven-day bins.
    The last bin absorbs days 358 to 365, so there is never a thin week 53.
    """
    doy = index.dayofyear.to_numpy().astype(int)
    after_feb29 = index.is_leap_year & (doy >= 60)
    doy = doy - after_feb29.astype(int)
    return np.minimum((doy - 1) // 7 + 1, 52)


def week_endings(start: date, end: date) -> pd.DatetimeIndex:
    """All Friday week endings between two dates, inclusive."""
    return pd.date_range(start, end, freq="W-FRI")
