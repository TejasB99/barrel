"""Degree days for PADDs, from NOAA's Climate Prediction Center (CPC).

A heating degree day (HDD) is one degree Fahrenheit of daily mean temperature below 65,
for one day. A cooling degree day (CDD) is one degree above 65. CPC publishes both for each
of the lower 48 states, already weighted by where people live inside the state. BARREL
averages the states into PADDs with the Census populations in
``data/reference/padd_weather_weights.json``. It never changes CPC's values. It corrects the
normals beside them, and leaves out months in which CPC's archive is wrong.

The ``degree_days`` table
    One row for each frequency, region, period and basis. A daily row holds one day. A
    weekly row adds up an EIA week, Saturday to Friday, and carries the Friday's date.

    basis       ``observed`` or ``forecast``. A day is never both, so the week in progress
                can have one row of each. Add the two rows to get the full-week outlook.
    days        Days with data. ``complete`` is True when a row has every day it should.
    *_normal    The normal for the same days, on the same footing, as ``hdd`` and ``cdd``. Use
                actual minus normal to compare one year with another. The raw values of
                different years are not on the same footing.
    *_normal_then
                The normal as it could have been worked out on that day. Use it wherever later
                knowledge must not leak in, as in a test of a model. Empty before 1999.
    known_at    When the numbers became public, in UTC. Filter on it for point-in-time work.

    Observed rows are DERIVED from state values that CPC reports. Forecast rows are FORECAST.

Normals
    The average for each calendar day over 1991 to 2020, smoothed with a centred 31-day
    window whose weights fall in a straight line from the middle day to the edges. When we
    built normals from half of the years and tested them on the other half, this cut the
    error by a fifth for both HDD and CDD, and wider windows added little. 29 February is
    the midpoint of 28 February and 1 March, because 30 years hold only eight leap days.
    CPC's own reports still compare with 1981 to 2010. Those years were colder, so CPC shows
    more warmth than BARREL does: 37 HDD below normal against 24 in the week to 25 December 2026.

    That average alone would mislead. CPC's observations turned colder in January 2020 (in
    the West) and in June 2022 (everywhere), and CPC does not say why. Its forecasts come
    from another source and read about 1 degree F warmer than its observations. Set against
    a plain normal, both show weather that never happened. So BARREL moves the normal to the
    same footing as the values beside it:

    * For an observed day, by the change in CPC's usual distance from the climate-division
      record of NOAA's National Centers for Environmental Information (NCEI). NCEI uses one
      method for all years, and EIA's degree days for census divisions are equal to it.
    * For a forecast day, by a fixed distance that we measured on past forecasts. See
      ``forecast_footing`` in the weights file.

    The normal for a calendar day therefore differs a little from year to year. Without this
    step, US weather since June 2022 would look 3.6% too cold in HDD and 11% too cool in CDD.
    With it, both agree with NCEI to within 0.2%. For P5 the HDD error falls from 11% to 0.3%.

    That normal knows later years: 1991 to 2020 for every date, and the distance to NCEI from
    the five years around it. ``*_normal_then`` does not. It is the average of the years before,
    moved by the change in CPC's distance from NCEI since those years. The change is the mean of
    the last 12 months that NCEI had published by that day. We tried 2 to 24 months, means and
    medians, and compared monthly departures from normal with NCEI's own. With 12 the error was
    smallest from 2005 to 2021, the years that decided, and also since 2022: 0.33 degree days a
    day, against 0.57 without the correction. After a sudden change it needs a year to follow.
    ``tools/compare_methods.py weather`` repeats the comparison.

Months left out
    A few months in CPC's archive are wrong. In December 2004, for example, missing
    temperatures became 32 degrees F: Washington and Arizona show 33 HDD on every day. BARREL
    leaves a region empty in any month in which it strays more than 1 degree F from its usual
    distance to the NCEI record. The limit for the US and P1 is half a degree, because their
    averages vary less. The US is empty in seven months: June 2002, December 2004, May 2008,
    September and October 2016, and April and May 2018.

Limits
    * CPC has no daily figures for Alaska or Hawaii, so ``P5`` and ``US`` mean the lower 48
      states and the District of Columbia.
    * CPC rounds each state to a whole degree day. That adds an error of one or two degree
      days to a weekly total.
    * ``*_normal`` is not point-in-time. Before 2021 it includes later years, and the distance to
      the NCEI record is a median of the five years around each date. ``*_normal_then`` is, except
      that the months left out were found with all years, and that NCEI's record is today's edition.
    * NCEI publishes a month about a week after it ends, so nothing screens the newest days.

NCEI asks users to cite its record: Vose and others (2014), NOAA Monthly U.S. Climate
Divisional Database (NClimDiv), doi:10.7289/V5M32STR.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from email.utils import parsedate_to_datetime
from functools import partial
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from ..core.normals import SMOOTHING_DAYS, by_year, day_of_year
from ..core.taxonomy import REGIONS
from ..store.raw import RawFile, SourceUnavailable

if TYPE_CHECKING:
    from ..ingest.build import IngestContext

log = logging.getLogger("barrel.weather")

SOURCE = "noaa_cpc"
BASE = "https://ftp.cpc.ncep.noaa.gov/htdocs/degree_days/weighted"
#: Our column name, and the word CPC uses for it.
KINDS = {"hdd": "Heating", "cdd": "Cooling"}
#: NCEI's monthly degree days by state, and its code for each kind.
NCEI = "noaa_ncei"
NCEI_BASE = "https://www.ncei.noaa.gov/monitoring-content/data/us/climdiv/monthly/current/"
NCEI_KINDS = {"hdd": "25", "cdd": "26"}
#: NCEI numbers the lower 48 states from 1, in the order of their names.
NCEI_STATES = ("AL AZ AR CA CO CT DE FL GA ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT "
               "NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY").split()
FIRST_YEAR = 1991
NORMAL_YEARS = (1991, 2020)
#: Months of NCEI's record behind the level of CPC's values at a point in time.
LEVEL_MONTHS = 12
#: A month of NCEI's record counts as public on this day of the next month. An assumption: NCEI publishes about a week after a month ends.
NCEI_DAY = 10
#: The coldest state-day since 1991 is 94 HDD and the hottest is 33 CDD. Anything above this is a missing-value code.
LARGEST_BELIEVABLE = 150
#: A region is missing for a day unless states with this share of its people have data.
MIN_COVERAGE = 0.95
#: A region is left out in a month that strays further than this (degrees F) from its usual distance to NCEI.
#: Since 1991, 95 months in 100 stray less than 0.25 degrees in the US and less than 0.75 in P4, the most variable region.
MAX_STRAY = {region: 0.5 if region in ("US", "P1") else 1.0 for region in REGIONS}
#: Files for past years do not change, so check them only once a quarter.
SETTLED_HOURS = 24 * 90
#: Longest wait between the last observed day and the first forecast day that BARREL will fill.
MAX_GAP_DAYS = 10
MEASURES = ["hdd", "cdd", "hdd_normal", "cdd_normal", "hdd_normal_then", "cdd_normal_then"]
COLUMNS = ["freq", "region", "period", "basis", *MEASURES, "days", "complete", "known_at"]


# ---------------------------------------------------------------------------
# When each value became public
# ---------------------------------------------------------------------------
#: CPC publishes a day's values two days later, at about 08:07 UTC. Its weekly reports follow at 08:30 UTC, and
#: the web server keeps the time of each one. Of the 4,091 days from 2015 to 2026 that can be tested, 95.5% were
#: public by 08:30 UTC. In the winter of 2013 to 2014 the run was at 16:05 to 16:30 UTC, still two days later.
#: Earlier years were calculated in October 2013, so for them the delay is an assumption.
OBSERVED_DELAY = timedelta(days=2, hours=8, minutes=30)
OBSERVED_DELAY_BEFORE_2015 = timedelta(days=2, hours=16, minutes=30)

#: Runs of days that CPC published more than three days late: first day, last day, and when they became public.
#: Shorter delays cannot matter to a weekly nowcast, because EIA reports at least five days after the week ends.
#: The times come from the same server listing, read on 29 December 2026. They are the latest possible times: some
#: runs (February 2018 and January 2021 above all) may only be files that CPC wrote again later.
LATE_RUNS: tuple[tuple[date, date, datetime], ...] = tuple(
    (date.fromisoformat(first), date.fromisoformat(last), datetime.fromisoformat(public).replace(tzinfo=timezone.utc))
    for first, last, public in (
        ("2018-02-01", "2018-02-28", "2018-03-03T08:30"),
        ("2020-01-14", "2020-01-17", "2020-01-20T16:46"),
        ("2021-01-01", "2021-01-24", "2021-01-26T20:32"),
        ("2022-01-04", "2022-01-07", "2022-01-10T08:30"),
        ("2023-09-20", "2023-09-25", "2023-09-27T22:54"),
        ("2023-09-28", "2023-09-30", "2023-10-03T08:30"),
        ("2023-10-02", "2023-10-08", "2023-10-10T21:31"),
        ("2024-04-14", "2024-04-22", "2024-04-25T20:19"),
        ("2024-06-02", "2024-06-07", "2024-06-10T15:25"),
        ("2026-05-31", "2026-06-02", "2026-06-05T20:06"),
        ("2026-07-27", "2026-08-02", "2026-08-04T22:40"),
        ("2026-11-05", "2026-11-10", "2026-11-12T23:18"),
    )
)


def degree_days_known_at(period: date) -> datetime:
    """When CPC's observed values for a day became public. For a week, pass its Friday.

    Friday's values normally appear on Sunday morning, three days before EIA's Wednesday
    report. A nowcast made just before the report can therefore use the whole week.

    CPC does not revise. All 1,296 state totals in 27 weekly reports from 2015 to 2026,
    each written two days after its week ended, equal the sums of today's daily files.
    """
    day = pd.Timestamp(period).date()
    for first, last, public in LATE_RUNS:
        if first <= day <= last:
            return public
    delay = OBSERVED_DELAY if day.year >= 2015 else OBSERVED_DELAY_BEFORE_2015
    return datetime.combine(day, time(0), tzinfo=timezone.utc) + delay


# ---------------------------------------------------------------------------
# Reading CPC files
# ---------------------------------------------------------------------------
_DAY = re.compile(r"\d{8}")
_ISSUED = re.compile(r"Issued \d{4}UTC (\d{8})")


def parse_table(data: bytes, kind: str) -> tuple[pd.DataFrame, date | None]:
    """Read a CPC state table: days down, states across. Also returns the issue date of a forecast.

    Blanks, text, negative numbers and very large numbers are missing-value codes, never zeros.
    """
    lines = [line.strip() for line in data.decode("ascii", "replace").splitlines() if line.strip()]
    if len(lines) < 5 or not lines[0].startswith(f"Product: Daily {kind} Degree Days"):
        raise ValueError(f"this is not a CPC daily {kind.lower()} table")
    if "StatesCONUS" not in lines[1] or lines[2] != "Weights: Population":
        raise ValueError("this is not CPC's population-weighted state table")
    header, *rows = (line.split("|") for line in lines[3:])
    if any(len(row) != len(header) for row in rows):
        raise ValueError("a row is longer or shorter than the header")
    is_day = np.array([bool(_DAY.fullmatch(name)) for name in header])  # leaves out the state and the forecast's Total column
    cells = np.array(rows, dtype=object)[:, is_day]
    numbers = pd.to_numeric(cells.ravel(), errors="coerce").astype(float).reshape(cells.shape)
    values = pd.DataFrame(numbers.T, index=pd.to_datetime(np.array(header)[is_day], format="%Y%m%d"), columns=[row[0] for row in rows])
    if values.empty or values.index.has_duplicates or values.columns.has_duplicates:
        raise ValueError("the table is empty, or repeats a day or a state")
    issued = _ISSUED.search(lines[0])
    return (values.where((values >= 0) & (values <= LARGEST_BELIEVABLE)),
            datetime.strptime(issued[1], "%Y%m%d").date() if issued else None)


def parse_weekly_report(text: str) -> tuple[date, dict[str, int]]:
    """Read CPC's printed weekly summary: its last day, and the week's total for each state and the US."""
    last = re.search(r"LAST DATE OF DATA COLLECTION PERIOD IS (\w{3}) +(\d+), (\d{4})", text)
    if not last:
        raise ValueError("this is not a CPC weekly degree-day report")
    population_weighted = text.split("BOTTLED TANK")[0]  # later sections use home-heating weights
    totals = re.findall(r"^ ([A-Z][A-Z ]*[A-Z]) +(-?\d+) +-?\d+ +-?\d+ ", population_weighted, flags=re.MULTILINE)
    return datetime.strptime(" ".join(last.groups()), "%b %d %Y").date(), {name: int(total) for name, total in totals}


# ---------------------------------------------------------------------------
# Observed days
# ---------------------------------------------------------------------------
def _check_year(kind: str, year: int, data: bytes) -> None:
    first = parse_table(data, kind)[0].index[0].date()
    if first != date(year, 1, 1):
        raise ValueError(f"the table for {year} starts on {first}")


def _is_settled(cached: RawFile | None, year: int) -> bool:
    """True for a cached file that reaches 31 December, so CPC has finished the year."""
    if cached is None or not cached.url:
        return False
    header = cached.path.read_text(encoding="ascii", errors="replace").splitlines()[3:4]
    return bool(header) and header[0].strip().endswith(f"|{year}1231")


def load_observed(ctx: IngestContext, today: date) -> dict[str, pd.DataFrame]:
    """Every observed day since FIRST_YEAR, by state."""
    years: dict[str, list[pd.DataFrame]] = {measure: [] for measure in KINDS}
    for year in range(FIRST_YEAR, today.year + 1):
        files = {}
        try:
            for measure, kind in KINDS.items():
                name = f"states_{kind.lower()}_{year}.txt"
                settled = _is_settled(ctx.raw.cached(SOURCE, name), year)
                files[measure] = ctx.raw.fetch(SOURCE, name, f"{BASE}/daily_data/{year}/StatesCONUS.{kind}.txt", check=partial(_check_year, kind, year),
                                               max_age_hours=SETTLED_HOURS if settled else None, may_be_missing=year == today.year)
        except SourceUnavailable:
            if year < today.year:
                raise
            log.info("CPC has no files for %s yet. The first day of a year appears on 3 January.", year)
            continue
        ctx.used(*files.values())
        for measure, f in files.items():
            years[measure].append(parse_table(f.path.read_bytes(), KINDS[measure])[0])
    tables = {measure: pd.concat(parts).sort_index() for measure, parts in years.items()}
    # Use every day up to the last one that has both heating and cooling. A day CPC left out becomes missing.
    calendar = pd.date_range(tables["hdd"].index[0], min(t.index[-1] for t in tables.values()), freq="D")
    return {measure: t.reindex(calendar) for measure, t in tables.items()}


# ---------------------------------------------------------------------------
# Forecast days
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Forecast:
    """One CPC issue: seven days, starting on the day of issue."""

    issued: date
    known_at: datetime
    states: dict[str, pd.DataFrame]


def _check_forecast(kind: str, data: bytes) -> None:
    if parse_table(data, kind)[1] is None:
        raise ValueError("this table does not say when the forecast was issued")


def _load_forecast(ctx: IngestContext, slot: str, folder: str, wanted: date | None = None) -> Forecast | None:
    """One forecast issue, or None if CPC does not have it. ``slot`` is its name in the raw cache."""
    files, states, issues = [], {}, set()
    for measure, kind in KINDS.items():
        try:
            f = ctx.raw.fetch(SOURCE, f"forecast_{kind.lower()}_{slot}.txt",
                              f"{BASE}/daily_forecasts_7day/{folder}/StatesCONUS.{kind}.txt", check=partial(_check_forecast, kind))
        except SourceUnavailable:
            return None
        files.append(f)
        states[measure], issued = parse_table(f.path.read_bytes(), kind)
        issues.add(issued)
    # The cache returns an older copy when a download fails, so confirm that this is the issue we asked for.
    if len(issues) != 1 or (wanted and issues != {wanted}):
        log.warning("The CPC forecast in slot %s is from %s, which is not the issue we need.", slot, sorted(issues))
        return None
    ctx.used(*files)
    issued = issues.pop()
    stamps = [parsedate_to_datetime(f.last_modified) for f in files if f.last_modified]
    usual = datetime.combine(issued, time(15), tzinfo=timezone.utc)
    return Forecast(issued, max(stamps, default=usual), states)


def load_forecast(ctx: IngestContext, observed_through: date) -> tuple[dict[str, pd.DataFrame], pd.Series]:
    """Forecast values for the days after the last observed one, by state, and when each became public.

    CPC's newest forecast starts on the day of issue, but observations stop two days earlier.
    The day between them comes from the forecast that CPC issued on that day.
    """
    latest = _load_forecast(ctx, "latest", "latest")
    if latest is None:
        ctx.build.report["warnings"].append("weather: CPC's forecast did not download, so the weather ends with the last observed day.")
        return {}, pd.Series(dtype="datetime64[ns, UTC]")
    gap = [observed_through + timedelta(days=n) for n in range(1, (latest.issued - observed_through).days)]
    issues = [_load_forecast(ctx, f"gap{n}", f"{day:%Y/%m/%d}", day) for n, day in enumerate(gap[:MAX_GAP_DAYS], 1)]
    states: dict[str, pd.DataFrame] = {}
    known: dict[pd.Timestamp, datetime] = {}
    for forecast in [*filter(None, issues), latest]:  # a later issue replaces an earlier one
        fresh = {m: t[t.index > pd.Timestamp(observed_through)] for m, t in forecast.states.items()}
        states = {m: t.combine_first(states[m]) if m in states else t for m, t in fresh.items()}
        known |= {day: forecast.known_at for day in fresh["hdd"].index}
    return states if known else {}, pd.Series(known, dtype="datetime64[ns, UTC]").sort_index()


# ---------------------------------------------------------------------------
# NCEI's record, the yardstick for CPC's values
# ---------------------------------------------------------------------------
def newest_edition(listing: bytes, measure: str) -> str:
    """The name of NCEI's latest file. NCEI replaces the file each month, and its name ends with the date."""
    names = re.findall(rf"climdiv-{measure}cst-v[\d.]+-\d{{8}}", listing.decode("utf-8", "replace"))
    if not names:
        raise ValueError(f"NCEI's folder lists no state file for {measure.upper()}")
    return max(names, key=lambda name: name[-8:])


def parse_ncei(data: bytes, measure: str) -> pd.DataFrame:
    """Read NCEI's monthly totals and return the mean for one day: months down, states across.

    Each line holds a state number, a zero, the code of the measure, a year, and twelve totals.
    NCEI counts 28 days in every February, even in a leap year.
    """
    lines = [(line[:10], line[10:].split()) for line in data.decode("ascii", "replace").splitlines()]
    if not lines or any(head[4:6] != NCEI_KINDS[measure] or len(totals) != 12 for head, totals in lines):
        raise ValueError(f"this is not NCEI's table of monthly {measure.upper()}")
    states = [(NCEI_STATES[int(head[:3]) - 1], int(head[6:]), *map(float, totals)) for head, totals in lines
              if int(head[:3]) <= len(NCEI_STATES) and int(head[6:]) >= FIRST_YEAR]
    table = pd.DataFrame(states, columns=["state", "year", *range(1, 13)]).set_index(["state", "year"]).stack().unstack("state")
    table.index = pd.PeriodIndex([pd.Period(year=year, month=month, freq="M") for year, month in table.index])
    table = table.where(table >= 0).dropna(how="all")  # months still to come hold a missing-value code
    return table.div(table.index.days_in_month.where(table.index.month != 2, 28), axis=0)


def load_ncei(ctx: IngestContext) -> dict[str, pd.DataFrame]:
    """NCEI's degree days for one day, by state and month."""
    listing = ctx.raw.fetch(NCEI, "editions.html", NCEI_BASE, check=lambda data: [newest_edition(data, m) for m in KINDS], max_age_hours=20)
    ctx.used(listing)
    tables = {}
    for measure in KINDS:
        name, url = f"states_{measure}.txt", NCEI_BASE + newest_edition(listing.path.read_bytes(), measure)
        have = ctx.raw.cached(NCEI, name)
        settled = have is not None and have.url == url and not have.stale
        f = ctx.raw.fetch(NCEI, name, url, check=partial(parse_ncei, measure=measure), max_age_hours=SETTLED_HOURS if settled else None)
        ctx.used(f)
        tables[measure] = parse_ncei(f.path.read_bytes(), measure)
    return tables


def monthly_means(days: pd.DataFrame) -> pd.DataFrame:
    """The mean of each month that has a value for every day."""
    months = days.groupby(days.index.to_period("M"))
    means = months.mean()
    return means.where(months.count().eq(means.index.days_in_month, axis=0))


def usual(distance: pd.DataFrame) -> pd.DataFrame:
    """The usual distance at each time: for each calendar month, the median of the five years around it.

    A median follows a lasting change in the right month and ignores one odd year. Months
    that are too new to have a median take the latest one for the same calendar month.
    """
    return distance.groupby(distance.index.month).transform(lambda years: years.rolling(5, center=True, min_periods=3).median().ffill())


@dataclass(frozen=True)
class Comparison:
    """CPC beside NCEI, by region and month. All values are means for one day."""

    ncei: dict[str, pd.DataFrame]
    distance: dict[str, pd.DataFrame]  # CPC minus NCEI, without the wrong months
    wrong: pd.DataFrame                # True where CPC strays too far from its usual distance


def compare_with_ncei(observed: dict[str, pd.DataFrame], ncei: dict[str, pd.DataFrame], weights: dict[str, pd.Series]) -> Comparison:
    """Measure CPC's distance from NCEI, and find the months in which CPC's archive is wrong."""
    distance = {}
    for measure, days in observed.items():
        cpc = monthly_means(days)
        other = ncei[measure].reindex(cpc.index)
        both = cpc.notna() & other.notna()  # a state counts only where both have a value
        distance[measure] = regional_means(cpc.where(both), weights) - regional_means(other.where(both), weights)
    warmer = distance["cdd"] - distance["hdd"]  # CDD minus HDD is the mean temperature less 65 degrees F
    wrong = (warmer - usual(warmer)).abs().gt(pd.Series(MAX_STRAY), axis="columns")[list(weights)]
    return Comparison({m: regional_means(t, weights) for m, t in ncei.items()}, {m: t.mask(wrong) for m, t in distance.items()}, wrong)


# ---------------------------------------------------------------------------
# States to regions, and normals
# ---------------------------------------------------------------------------
def load_weights(doc: dict) -> dict[str, pd.Series]:
    """Population behind each CPC state row, for every region. ``doc`` is ``padd_weather_weights.json``."""
    population, merged = doc["population"], doc["cpc_rows"]
    folded = {s for row, members in merged.items() for s in members if s != row}
    rows = {s: float(sum(population[m] for m in merged.get(s, [s])))
            for s in population if s not in folded and s not in doc["not_covered"]}
    return {r.id: pd.Series({s: w for s, w in rows.items() if not r.states or s in r.states}) for r in REGIONS.values()}


def regional_means(states: pd.DataFrame, weights: dict[str, pd.Series]) -> pd.DataFrame:
    """Population-weighted average of the states in each region.

    If a small state is missing, the others stand in for it. If states with more than 5% of
    the people are missing, so is the region.
    """
    out = {}
    for region, weight in weights.items():
        values = states.reindex(columns=weight.index)
        present = values.notna().astype(float).dot(weight)
        out[region] = (values.fillna(0.0).dot(weight) / present).where(present >= MIN_COVERAGE * weight.sum())
    return pd.DataFrame(out)


def in_normal_years(table: pd.DataFrame) -> pd.DataFrame:
    return table[(table.index.year >= NORMAL_YEARS[0]) & (table.index.year <= NORMAL_YEARS[1])]


def daily_normals(regions: pd.DataFrame) -> pd.DataFrame:
    """Average for each calendar day, smoothed and indexed by (month, day)."""
    base = in_normal_years(regions)
    base = base[(base.index.month != 2) | (base.index.day != 29)]
    by_day = base.groupby([base.index.month, base.index.day])
    years = NORMAL_YEARS[1] - NORMAL_YEARS[0] + 1
    if len(by_day) != 365 or by_day.count().to_numpy().min() < 0.8 * years:
        raise ValueError(f"normals need nearly all of {NORMAL_YEARS[0]} to {NORMAL_YEARS[1]}, and too much is missing")
    raw = by_day.mean()
    weights = np.bartlett(SMOOTHING_DAYS + 2)[1:-1]
    weights /= weights.sum()
    half = SMOOTHING_DAYS // 2
    around = np.vstack([raw.to_numpy()[-half:], raw.to_numpy(), raw.to_numpy()[:half]])  # 1 January follows 31 December
    smooth = pd.DataFrame({c: np.convolve(around[:, i], weights, mode="valid") for i, c in enumerate(raw.columns)}, index=raw.index)
    smooth.loc[(2, 29), :] = (smooth.loc[(2, 28)] + smooth.loc[(3, 1)]) / 2
    return smooth.sort_index()


def by_calendar_month(table: pd.DataFrame, months: pd.PeriodIndex) -> pd.DataFrame:
    """The table's average January, February and so on, repeated for each of ``months``."""
    return table.groupby(table.index.month).mean().reindex(months.month).set_axis(months)


def normals_by_date(days: pd.DatetimeIndex, regions: dict[str, pd.DataFrame], comparison: Comparison) -> dict[str, pd.DataFrame]:
    """The normal for each date, on the footing that CPC's values had at the time.

    A month's normal is NCEI's 1991 to 2020 mean plus CPC's usual distance from NCEI at that
    time. The daily normals move by the difference, along straight lines between mid-months.
    """
    months = pd.period_range(comparison.wrong.index[0], days[-1] + timedelta(days=31), freq="M")
    middle = (months.to_timestamp() - days[0]).days + months.days_in_month / 2
    out = {}
    for measure, values in regions.items():
        cpc, ncei = (by_calendar_month(in_normal_years(t), months) for t in (monthly_means(values), comparison.ncei[measure]))
        move = usual(comparison.distance[measure].reindex(months)) + ncei - cpc
        by_day = pd.DataFrame({region: np.interp((days - days[0]).days, middle, move[region]) for region in values}, index=days)
        plain = daily_normals(values).reindex(pd.MultiIndex.from_arrays([days.month, days.day])).set_axis(days)
        out[measure] = (plain + by_day).clip(lower=0)
    return out


def normals_then(days: pd.DatetimeIndex, regions: dict[str, pd.DataFrame], comparison: Comparison) -> dict[str, pd.DataFrame]:
    """The normal that could have been worked out on each day: from the years before, on the footing that CPC's values had by then.

    The average of the years before stands on their footing. So it moves by the change since then in how much warmer CPC
    reads than NCEI, as far as NCEI's record was public.
    """
    year, day = days.year.to_numpy() - days[0].year, day_of_year(days)
    plain = {m: pd.DataFrame({r: by_year(days, values[r].reindex(days).to_numpy(dtype=float))[year, day] for r in values}, index=days) for m, values in regions.items()}
    warmer = comparison.distance["cdd"] - comparison.distance["hdd"]            # CDD minus HDD is the mean temperature less 65 degrees F
    months, public = warmer.index, (warmer.index + 1).to_timestamp() + timedelta(days=NCEI_DAY - 1)
    newest = public.searchsorted(days, side="right") - 1
    moved = np.zeros((len(days), warmer.shape[1]))
    for y in np.unique(days.year):
        before = warmer[months.year < y]
        gap = warmer - before.groupby(before.index.month).mean().reindex(months.month).set_axis(months)
        level = gap.rolling(LEVEL_MONTHS, min_periods=LEVEL_MONTHS // 2).mean().to_numpy()
        now = np.flatnonzero((days.year == y) & (newest >= 0))
        moved[now] = np.nan_to_num(level[newest[now]])
    return for_warmer_values(plain, pd.DataFrame(moved, index=days, columns=warmer.columns))


def for_warmer_values(normals: dict[str, pd.DataFrame], degrees: pd.Series | pd.DataFrame) -> dict[str, pd.DataFrame]:
    """The normals for a source that reads this many degrees F warmer.

    Warmer means fewer heating and more cooling degree days. The normals say how to split it.
    """
    heating = normals["hdd"] / (normals["hdd"] + normals["cdd"])
    return {"hdd": (normals["hdd"] - heating * degrees).clip(lower=0), "cdd": normals["cdd"] + (1 - heating) * degrees}


# ---------------------------------------------------------------------------
# The table
# ---------------------------------------------------------------------------
def week_ending(days: pd.DatetimeIndex | pd.Series) -> pd.DatetimeIndex:
    """The Friday that closes each day's EIA week, which runs from Saturday to Friday."""
    index = pd.DatetimeIndex(days)
    return index + pd.to_timedelta((4 - index.weekday) % 7, unit="D")


def daily_rows(values: dict[str, pd.DataFrame], normals: dict[str, dict[str, pd.DataFrame]], known_at: pd.Series, basis: str) -> pd.DataFrame:
    """One row for each region and day. A day has data only when both HDD and CDD are known. ``normals`` has the end of a column name for each kind of normal."""
    days = values["hdd"].index
    parts = [
        pd.DataFrame({
            "freq": "D", "region": region, "period": days, "basis": basis,
            **{m: values[m][region].to_numpy() for m in KINDS},
            **{f"{m}_{name}": kind[m][region].reindex(days).to_numpy() for name, kind in normals.items() for m in KINDS},
            "known_at": known_at.reindex(days).array,
        })
        for region in values["hdd"].columns
    ]
    table = pd.concat(parts, ignore_index=True)
    table["complete"] = table[list(KINDS)].notna().all(axis=1)
    table["days"] = table.complete.astype(int)
    return table[COLUMNS]


def weekly_rows(daily: pd.DataFrame) -> pd.DataFrame:
    """Add daily rows up to EIA weeks. Days without data are left out of the sums, the normals and the count."""
    usable = daily.assign(period=week_ending(daily.period), **{m: daily[m].where(daily.complete) for m in MEASURES})
    groups = usable.groupby(["region", "period", "basis"], sort=False)
    weeks = groups[MEASURES].sum(min_count=1).join(groups.agg(days=("days", "sum"), known_at=("known_at", "max"))).reset_index()
    return weeks.assign(freq="W", complete=weeks.days == 7)[COLUMNS]


def build_table(observed: dict[str, pd.DataFrame], forecast: dict[str, pd.DataFrame], forecast_known: pd.Series,
                weights: dict[str, pd.Series], comparison: Comparison, forecast_footing: pd.Series) -> pd.DataFrame:
    """The full ``degree_days`` table from state values. The wrong months in ``comparison`` stay empty."""
    days = observed["hdd"].index
    wrong = comparison.wrong.loc[days.to_period("M")].to_numpy()
    regions = {m: regional_means(t, weights).mask(wrong) for m, t in observed.items()}
    every = days.append(forecast["hdd"].index) if forecast else days
    normals = {"normal": normals_by_date(every, regions, comparison), "normal_then": normals_then(every, regions, comparison)}
    daily = [daily_rows(regions, normals, pd.Series([degree_days_known_at(d) for d in days], index=days), "observed")]
    if forecast:
        ahead = {m: regional_means(t, weights) for m, t in forecast.items()}
        daily.append(daily_rows(ahead, {name: for_warmer_values(kind, forecast_footing) for name, kind in normals.items()}, forecast_known, "forecast"))
    table = pd.concat([*daily, *(weekly_rows(d) for d in daily)], ignore_index=True)
    table[MEASURES] = table[MEASURES].round(3)
    return table.sort_values(["freq", "region", "period", "basis"], ignore_index=True)


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------
def _check_against_cpc(ctx: IngestContext, doc: dict, observed: dict[str, pd.DataFrame], table: pd.DataFrame) -> None:
    """Compare the latest week with the totals that CPC prints itself for the same Saturday to Friday."""
    cpc_weights = pd.Series(doc["cross_check"]["population_2010"], dtype=float)
    names_file = ctx.raw.fetch(SOURCE, "state_names.txt", f"{BASE}/daily_data/regions/StatesCONUS.txt",
                               check=lambda data: data.index(b"WY|Wyoming"), max_age_hours=SETTLED_HOURS)
    ctx.used(names_file)
    codes = {name.strip().upper(): code for code, _, name in
             (line.partition("|") for line in names_file.path.read_text(encoding="ascii").splitlines()[1:]) if name}
    for measure, kind in KINDS.items():
        f = ctx.raw.fetch(SOURCE, f"cpc_week_friday_{kind.lower()}.txt", f"{BASE}/legacy_files/{kind.lower()}/statesCONUS/Friday.txt",
                          check=lambda data: parse_weekly_report(data.decode("ascii", "replace")))
        ctx.used(f)
        friday, printed = parse_weekly_report(f.path.read_text(encoding="ascii", errors="replace"))
        week = observed[measure].loc[pd.Timestamp(friday) - timedelta(days=6): pd.Timestamp(friday)]
        states = pd.Series({codes[name]: total for name, total in printed.items() if name in codes}, dtype=float)
        apart = (week.sum(min_count=7).reindex(states.index) - states).abs()
        us = printed["UNITED STATES"]
        same_weights = float(regional_means(week, {"US": cpc_weights})["US"].sum(min_count=7))
        row = table[(table.freq == "W") & (table.region == "US") & (table.basis == "observed") & (table.period == pd.Timestamp(friday))]
        ours = float(row[measure].iloc[0]) if len(row) else float("nan")
        ctx.build.check(
            f"weekly {measure.upper()} matches CPC's printed report",
            len(states) == 48 and bool((apart <= 1).all()) and abs(same_weights - us) <= 5,
            f"Week ending {friday}: {int((apart <= 1).sum())} of {len(states)} state totals agree with CPC's printed report. "
            f"US {measure.upper()}: CPC {us}, BARREL {same_weights:.1f} with CPC's 2010 weights and {ours:.1f} with 2020 weights.",
            critical=False)


def _check_against_ncei(ctx: IngestContext, table: pd.DataFrame, comparison: Comparison, footing: dict, today: date) -> None:
    """Name the months left out, and test the normals for observed and forecast days against NCEI's record."""
    check = partial(ctx.build.check, critical=False)
    wrong = comparison.wrong
    counts = ", ".join(f"{region} {n}" for region, n in wrong.sum().items() if n) or "none"
    check("no weather month of the last two years is wrong", not wrong.tail(24).any(axis=None),
          f"Months left out because CPC's values are wrong: {counts}. The US is empty in {', '.join(map(str, wrong.index[wrong.US])) or 'no month'}. "
          "The check warns if one is less than two years old.")

    # Do our departures from normal agree with NCEI's, which come from one method for all years?
    daily = table[(table.freq == "D") & (table.basis == "observed") & table.complete]
    apart = {}
    for measure, monthly in comparison.ncei.items():
        theirs = (monthly - by_calendar_month(in_normal_years(monthly), monthly.index)).tail(36)
        ours = (daily[measure] - daily[f"{measure}_normal"]).groupby([daily.period.dt.to_period("M"), daily.region]).mean().unstack()
        apart[measure.upper()] = (ours.reindex(theirs.index) - theirs).mean()
    apart, last = pd.DataFrame(apart).stack(), theirs.index[-1]
    region, kind = furthest = apart.abs().idxmax()
    check("departures from normal agree with NCEI", bool((apart.abs() <= 0.2).all()),
          f"Over the 36 months to {last}, BARREL's departure from normal differs from NCEI's by {apart['US', 'HDD']:+.2f} degree days a day for US HDD and "
          f"{apart['US', 'CDD']:+.2f} for US CDD. The largest difference is {apart[furthest]:+.2f}, for {region} {kind}. Since 2000 it has not passed 0.15.")

    # The normals for forecast days hold only while CPC's observations stay where they were when we measured the forecasts.
    warmer = comparison.distance["cdd"] - comparison.distance["hdd"]
    then = by_calendar_month(warmer.loc[footing["first_month"]: footing["last_month"]], warmer.index)
    moved = (warmer - then).dropna(how="all").tail(3).mean()
    region, late = moved.abs().sort_values(ascending=False).index[0], (today - last.end_time.date()).days
    check("CPC's temperatures have not shifted", bool((moved.abs() <= 0.5).all()) and late <= 75,
          f"In the three months to {last}, CPC's observations were at most {abs(moved[region]):.1f} degrees F ({region}) from where they stood when BARREL measured "
          "CPC's forecasts against them. Above 0.5, measure 'forecast_footing' in padd_weather_weights.json again."
          + (f" NCEI has not updated its record for {late} days." if late > 75 else ""))


def stuck_states(hdd: pd.DataFrame) -> list[str]:
    """States that repeat one HDD value of 10 or more for at least 10 days in the last 60."""
    recent = hdd.tail(60)
    repeats = ((recent.diff() == 0) & (recent >= 10)).astype(float)
    return list(repeats.columns[repeats.rolling(9).sum().eq(9).any()])


def _run_checks(ctx: IngestContext, observed: dict[str, pd.DataFrame], table: pd.DataFrame, wrong: pd.DataFrame, today: date) -> None:
    """Record coverage, gaps, ranges and freshness. ``observed`` is everything CPC published.

    Only the range check is critical. Values that far out mean that CPC changed its files, so
    the previous table must stay in use. The others can fail for ordinary reasons.
    """
    check = partial(ctx.build.check, critical=False)
    daily = table[(table.freq == "D") & (table.basis == "observed")]
    first, last = daily.period.min().date(), daily.period.max().date()
    empty = daily[~daily.complete]
    left_out = wrong.stack().reindex(pd.MultiIndex.from_arrays([empty.period.dt.to_period("M"), empty.region])).to_numpy(dtype=bool)
    check("weather has no unexplained gaps", bool(left_out.all()) and first <= date(2000, 1, 1),
          f"{daily.period.nunique():,} days from {first} to {last} in {daily.region.nunique()} regions. {left_out.sum() / len(daily):.1%} of region-days are "
          f"left out because CPC's values are wrong. {(~left_out).sum()} others are missing.")
    absent = {m: int(t.isna().all(axis=1).sum()) for m, t in observed.items()}
    holes = {m: int(t.isna().sum().sum()) for m, t in observed.items()}
    check("CPC has a value for every state and day", not any(holes.values()),
          f"Days CPC left out: {absent['hdd']} heating, {absent['cdd']} cooling. State-days without a value: {holes['hdd']} heating, {holes['cdd']} cooling.")
    stuck = stuck_states(observed["hdd"])
    check("no state repeats one temperature for ten days", not stuck,
          f"States that repeat one HDD value of 10 or more for at least 10 days in the last 60: {', '.join(stuck) or 'none'}. "
          "Good data since 1991 never repeats one for more than 7 days. Missing temperatures did so for all of December 2004.")
    top = {m: float(t.max().max()) for m, t in observed.items()}
    us = daily[(daily.region == "US") & (daily.period.dt.year < today.year)]
    by_year = us.groupby(us.period.dt.year)
    years = by_year[MEASURES].sum()[by_year.complete.all()]
    ratio = {m: years[m] / years[f"{m}_normal"] for m in KINDS}
    check("degree days are in a believable range", top["hdd"] <= 110 and top["cdd"] <= 45 and bool(ratio["hdd"].between(0.75, 1.25).all() and ratio["cdd"].between(0.6, 1.5).all()),
          f"Largest state-day: {top['hdd']:.0f} HDD and {top['cdd']:.0f} CDD. US years without a gap run from {years.hdd.min():,.0f} to {years.hdd.max():,.0f} HDD "
          f"and from {years.cdd.min():,.0f} to {years.cdd.max():,.0f} CDD, or {ratio['hdd'].min():.0%} to {ratio['hdd'].max():.0%} and "
          f"{ratio['cdd'].min():.0%} to {ratio['cdd'].max():.0%} of normal.", critical=True)
    check("weather is up to date", (today - last).days <= 4, f"The last observed day is {last}, {(today - last).days} days ago. Two days is usual.")
    ahead = table[(table.freq == "D") & (table.basis == "forecast") & (table.region == "US")]
    reach = f"{len(ahead)} days, {ahead.period.min().date()} to {ahead.period.max().date()}" if len(ahead) else "CPC's forecast was not available"
    joined = bool(len(ahead)) and len(ahead) == (ahead.period.max().date() - last).days
    check("weather forecast follows the last observed day", joined, f"Forecast: {reach}." + ("" if joined or not len(ahead) else " Some days after the last observed day have no forecast."))


def ingest(ctx: IngestContext, today: date | None = None) -> None:
    """Build the ``degree_days`` table. A source file that cannot be read stops the stage, and the previous table stays in use."""
    today = today or datetime.now(timezone.utc).date()
    doc = json.loads((ctx.settings.reference_dir / "padd_weather_weights.json").read_text(encoding="utf-8"))
    weights, footing = load_weights(doc), doc["forecast_footing"]
    observed = load_observed(ctx, today)
    forecast, forecast_known = load_forecast(ctx, observed["hdd"].index[-1].date())
    comparison = compare_with_ncei(observed, load_ncei(ctx), weights)
    table = build_table(observed, forecast, forecast_known, weights, comparison, pd.Series(footing["degrees_f"]))
    _run_checks(ctx, observed, table, comparison.wrong, today)
    _check_against_ncei(ctx, table, comparison, footing, today)
    try:
        _check_against_cpc(ctx, doc, observed, table)
    except (SourceUnavailable, ValueError, KeyError) as exc:
        ctx.build.check("weekly degree days match CPC's printed report", False, f"CPC's printed weekly report could not be compared: {exc}", critical=False)
    ctx.build.write("degree_days", table)
