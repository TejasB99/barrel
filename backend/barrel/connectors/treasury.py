"""US Treasury bill rates, for the financing cost of a cargo or of stored barrels.

A bill rate is a public, dated price for borrowing over a few weeks. It is close to a floor:
a trading company pays more, by a credit margin that BARREL cannot know. Let the user set
that margin.

The ``rates`` table
    One row for each business day, tenor and basis, from January 2002.

    tenor    ``4W``, ``13W`` or ``26W``.
    pct      Percent a year. Zero and small negative values are real.
    basis    ``coupon_equivalent``: a yield on the money paid, over a 365 or 366-day year.
             Use this one. Cost = value x pct / 100 x days / 365.
             ``bank_discount``: the market quote, on the face value and a 360-day year.
             It is lower than the true cost, so do not use it for financing.

    The Federal Reserve Bank of New York collects the prices at about 3:30 p.m. Eastern. The
    Treasury publishes the rates after that. For a point-in-time view, use the last date
    before the day in question.

Source
    One CSV file for each year from home.treasury.gov. The Treasury adds tenors over time, so
    columns are read by name and never by position.
"""

from __future__ import annotations

import io
import re
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING

import pandas as pd

from ..core.calendar import EASTERN
from ..store.raw import NotPublished, RawStore, SourceUnavailable

if TYPE_CHECKING:
    from ..ingest.build import IngestContext

SOURCE = "us_treasury"
FOLDER = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv"
FIRST_YEAR = 2002                                      # the feed holds nothing earlier
TENORS = {"4 WEEKS": "4W", "13 WEEKS": "13W", "26 WEEKS": "26W"}
BASES = {"BANK DISCOUNT": "bank_discount", "COUPON EQUIVALENT": "coupon_equivalent"}
DAYS = {"4W": 28, "13W": 91, "26W": 182}
COLUMNS = ["date", "tenor", "pct", "basis"]

#: The last rows of a year appear in the first days of the next one. After this many days, the year's file is final.
SETTLED_AFTER = timedelta(days=10)
#: How often to look again at a final file, in case the Treasury corrects it.
SETTLED_HOURS = 24 * 180
#: The two bases are rounded separately and the year can have 365 or 366 days. Together that explains up to 0.02 points.
BASIS_TOLERANCE = 0.03
STALE_DAYS = 7


def file_url(year: int) -> str:
    return f"{FOLDER}/{year}/all?type=daily_treasury_bill_rates&field_tdr_date_value={year}&page&_format=csv"


def parse(data: bytes) -> pd.DataFrame:
    """One year's file as ``date, tenor, pct, basis``. Blank cells are left out, never read as zero."""
    wide = pd.read_csv(io.BytesIO(data))
    columns = {}
    for name in wide.columns:
        found = re.fullmatch(r"(\d+ WEEKS) (BANK DISCOUNT|COUPON EQUIVALENT)", name.strip().upper())
        if found and found[1] in TENORS:
            columns[name] = (TENORS[found[1]], BASES[found[2]])
    if "Date" not in wide.columns or len(columns) != len(TENORS) * len(BASES):
        raise ValueError(f"unexpected columns in the Treasury file: {', '.join(map(str, wide.columns))[:200]}")
    table = wide.melt("Date", list(columns), value_name="pct").dropna(subset=["pct"])
    return pd.DataFrame({
        "date": pd.to_datetime(table.Date, format="%m/%d/%Y"),
        "tenor": table.variable.map(lambda c: columns[c][0]),
        "pct": table.pct.astype(float),
        "basis": table.variable.map(lambda c: columns[c][1]),
    })[COLUMNS]


def _check_file(year: int):
    """A check for one year's download. An HTML error page or another year's file must not replace a good copy."""
    def check(data: bytes) -> None:
        years = set(parse(data).date.dt.year)
        if not years:
            raise NotPublished(f"no rates for {year}")
        if years != {year}:
            raise ValueError(f"expected rates for {year}, found {sorted(years)}")
    return check


def _max_age(store: RawStore, year: int) -> float | None:
    """Skip the download when a past year's file was last checked after that year was complete."""
    cached = store.cached(SOURCE, f"bill_rates_{year}.csv")
    final = date(year, 12, 31) + SETTLED_AFTER
    return SETTLED_HOURS if cached and date.fromisoformat(cached.checked_at[:10]) > final else None


def coupon_equivalent(discount_pct: float, days: int) -> float:
    """Yield on the price paid, from a bank discount quote. Valid for bills of up to 26 weeks."""
    d = discount_pct / 100
    return 100 * 365 * d / (360 - d * days)


def basis_gap(rates: pd.DataFrame) -> pd.Series:
    """Published coupon equivalent minus our own calculation from the bank discount, in percentage points."""
    wide = rates.pivot(index=["date", "tenor"], columns="basis", values="pct").dropna()
    days = wide.index.get_level_values("tenor").map(DAYS).to_numpy()
    return wide.coupon_equivalent - coupon_equivalent(wide.bank_discount, days)


def ingest(ctx: IngestContext) -> None:
    """Write ``rates`` from one file for each year since 2002."""
    today = datetime.now(EASTERN).date()
    frames = []
    for year in range(FIRST_YEAR, today.year + 1):
        name = f"bill_rates_{year}.csv"
        try:
            f = ctx.raw.fetch(SOURCE, name, file_url(year), check=_check_file(year), max_age_hours=_max_age(ctx.raw, year), may_be_missing=year == today.year)
        except SourceUnavailable:
            # The Treasury has no file for a new year until its first business day has closed.
            if year == today.year and today <= date(year, 1, 1) + SETTLED_AFTER:
                ctx.note(f"The Treasury has no bill rates for {year} yet. The last ones are from {year - 1}.")
                continue
            raise
        ctx.used(f)
        frames.append(parse(f.path.read_bytes()))
    table = pd.concat(frames).sort_values(["date", "tenor", "basis"], ignore_index=True)

    check = ctx.build.check
    last = table.date.max().date()
    repeated = int(table.duplicated(["date", "tenor", "basis"]).sum())
    weekend = int((table.date.dt.weekday >= 5).sum())
    check("bill rates have one value per day, tenor and basis", repeated == 0 and weekend == 0,
          f"{table.date.nunique():,} business days from {table.date.min():%Y-%m-%d} to {last}; {repeated} repeated, {weekend} on a weekend")
    if repeated == 0:
        gap = basis_gap(table).abs()
        check("bill yields agree with their discount quotes", bool(gap.max() <= BASIS_TOLERANCE),
              f"{len(gap):,} pairs; largest gap {gap.max():.3f} percentage points", critical=False)
    check("bill rates are current", (today - last).days <= STALE_DAYS, f"latest {last}, {(today - last).days} days ago", critical=False)
    ctx.build.write("rates", table)
