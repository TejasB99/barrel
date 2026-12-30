"""Reading an inventory series the way an analyst does: level, pace, what is normal, and what usually follows.

Everything here compares a period with the same period of earlier years, and never uses a later
year. Stocks are in MMbbl and rates of change in kb/d.

Weekly and monthly series answer the same questions. Where a weekly reading looks back over
four weeks, a monthly reading looks back over one month. :data:`SPANS` holds the pairs.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..core.calendar import season_week
from .seasonality import Spec, in_pandemic, seasonal_chart, seasonal_table, streak, usual_before

WEEK = pd.Timedelta(days=7)
_DIGITS = ("three", "four", "five", "six", "seven", "eight", "nine", "ten")


@dataclass(frozen=True)
class Spans:
    """How many periods make up each stretch of time that the screens compare."""

    noun: str
    month: int                              # pace, the error of the pattern, and what followed
    quarter: int
    year: int
    smooth: int                             # the rolling average drawn over builds and draws
    ahead: int                              # half a year: how far to look for the low
    levels: tuple[int, ...]                 # periods back at which a reading repeats the level
    moves: tuple[int, ...]                  # stretches over which it adds up the changes


SPANS = {
    "W": Spans("week", month=4, quarter=13, year=52, smooth=4, ahead=26, levels=(0, 4, 13, 52), moves=(1, 4, 13, 52)),
    "M": Spans("month", month=1, quarter=3, year=12, smooth=3, ahead=6, levels=(0, 1, 3, 12), moves=(1, 3, 6, 12)),
}


@dataclass(frozen=True)
class Level:
    """The series on one date, against the same time of year in earlier years."""

    periods: int                            # weeks or months before the latest
    date: pd.Timestamp
    value: float
    deviation_pct: float | None
    percentile: float | None
    robust_z: float | None


@dataclass(frozen=True)
class Move:
    """The change over the last few periods, and the usual change over the same periods. MMbbl."""

    periods: int
    change: float | None
    normal: float | None


@dataclass(frozen=True)
class Shift:
    """How far normal itself has moved: the last five full years against the five before them."""

    pct: float
    recent: float                           # average level of the last five full years
    earlier: float                          # average level of the five years before
    against_earlier_pct: float | None       # the latest level against the same week in those five earlier years


@dataclass(frozen=True)
class YearBehind:
    """A year in the average: its level at the time of year of the reading. In a year with 53 Fridays two weeks share the last place, and their mean counts."""

    year: int
    value: float
    days: tuple[pd.Timestamp, ...]


@dataclass(frozen=True)
class Extreme:
    """The last year in which stocks were lower at this time of year, or higher when they are above average."""

    side: str                               # low or high
    since: int | None                       # None: no year in the history was lower, or higher
    first: int                              # first year compared


@dataclass(frozen=True)
class Restated:
    """A month in which EIA changed what a stock figure counts, so that levels before and after it do not compare in full."""

    date: pd.Timestamp
    size: float                             # the part of the step that was neither a build nor a draw, MMbbl


@dataclass(frozen=True)
class Low:
    """When stocks would meet the lowest level of recent years at the current pace."""

    days: int | None                        # 0 when they are below it already, None when they would not meet it
    date: pd.Timestamp | None
    level: float | None
    note: str


@dataclass(frozen=True)
class Reading:
    date: pd.Timestamp
    percentile_change_4: float | None       # points, over four weeks or one month
    percentile_change_52: float | None
    pace: float | None                      # average change over four weeks or one month, kb/d
    normal_pace: float | None               # the same weeks in earlier years, kb/d
    pattern_error: float | None             # typical miss of the seasonal pattern over the same span, MMbbl
    cumulative_deviation: float | None      # a quarter of changes beyond normal, MMbbl
    streak: int
    change_percentile: float | None         # the latest change among all earlier changes at this time of year
    change_years: int
    levels: tuple[Level, ...]
    moves: tuple[Move, ...]
    shift: Shift | None
    extreme: Extreme | None
    low: Low

    @property
    def normal_shift_pct(self) -> float | None:
        return self.shift.pct if self.shift else None

    @property
    def weeks_to_low(self) -> int | None:
        return None if self.low.days is None else round(self.low.days / 7)

    @property
    def low_note(self) -> str:
        return self.low.note


def spell(years: int) -> str:
    """``five`` or ``12``, for a label such as "five-year average"."""
    return _DIGITS[years - 3] if 3 <= years <= 10 else str(years)


def shift(when: pd.Timestamp, periods: int, freq: str) -> pd.Timestamp:
    """The period so many steps later, or earlier when negative. A month end stays a month end."""
    return when + (periods * WEEK if freq == "W" else pd.offsets.MonthEnd(periods))


def restatements(level: pd.Series, published: pd.Series, share: float = 0.01, least: float = 0.05) -> tuple[Restated, ...]:
    """Months in which the level moved by something other than the stock change that EIA published.

    EIA works out the change of a month on one basis. When its survey covers more companies, or
    when it stops counting crude on the leases (January 2005), the level steps and the published
    change does not. ``level`` is in MMbbl and ``published`` in kb/d. Steps under 1% of the level,
    or under 0.05 MMbbl, are rounding and small corrections.
    """
    level = level.dropna()
    if level.empty or published.empty:
        return ()
    moved = level.diff().where(_consecutive(level.index, "M"))
    step = (moved - published.reindex(level.index) * level.index.days_in_month / 1000).dropna()
    return tuple(Restated(d, float(x)) for d, x in step.items() if abs(x) >= max(least, share * level[d]))


def like_for_like(s: pd.Series, restated: tuple[Restated, ...]) -> pd.Series:
    """Earlier levels moved by the steps that came after them, as if EIA had always counted what it counts now."""
    return s + sum((np.where(s.index < r.date, r.size, 0.0) for r in restated), np.zeros(len(s)))


def _steps(s: pd.Series, freq: str, restated: tuple[Restated, ...]) -> pd.Series:
    """The change from one period to the next. Without the period before, or on another basis, there is none."""
    return s.diff().where(_consecutive(s.index, freq) & ~s.index.isin([r.date for r in restated]))


def changes(s: pd.Series, freq: str = "W", spec: Spec = Spec(), restated: tuple[Restated, ...] = ()) -> pd.DataFrame:
    """Builds and draws, the normal change for the time of year, and the rolling average. MMbbl."""
    s = s.dropna()
    change = _steps(s, freq, restated)
    out = pd.DataFrame({"change": change, "normal": seasonal_table(change, freq, spec)["avg"].reindex(s.index)}, index=s.index).astype(float)
    out["average"] = change.rolling(SPANS[freq].smooth).mean()
    out["excess"] = out.change - out.normal
    return out


def weekly_changes(s: pd.Series, spec: Spec = Spec()) -> pd.DataFrame:
    """:func:`changes` for a weekly series."""
    return changes(s, "W", spec)


def _consecutive(index: pd.DatetimeIndex, freq: str = "W") -> np.ndarray:
    """True where the previous observation is exactly one period earlier. A gap is not a weekly change."""
    if not len(index):
        return np.array([], dtype=bool)
    if freq == "M":
        month = index.year.to_numpy() * 12 + index.month.to_numpy()
        return np.r_[False, np.diff(month) == 1]
    return np.r_[False, (index[1:] - index[:-1]) == WEEK]


def reading(s: pd.Series, at: pd.Timestamp | None = None, spec: Spec = Spec(), freq: str = "W", restated: tuple[Restated, ...] = ()) -> Reading:
    s = s.dropna()
    s = s[s.index <= at] if at is not None else s
    if s.empty:
        raise LookupError("There are no figures on or before this date.")
    restated = tuple(r for r in restated if r.date <= s.index[-1])
    span, when, table, moves = SPANS[freq], s.index[-1], seasonal_table(s, freq, spec), changes(s, freq, spec, restated)
    pct = table.percentile
    back = lambda periods: _f(pct.iloc[-1] - pct.get(shift(when, -periods, freq), np.nan))
    pace, normal = _pace(moves.change, when, freq), _pace(moves.normal, when, freq)
    miss = moves.excess.rolling(span.month).sum().loc[shift(when, -5 * span.year, freq):].abs()
    rank, years = _change_rank(moves.change, freq)
    return Reading(
        date=when, percentile_change_4=back(span.month), percentile_change_52=back(span.year), pace=pace, normal_pace=normal,
        pattern_error=_f(miss.mean()) if miss.notna().sum() >= span.year else None,
        cumulative_deviation=_total(moves.excess, span.quarter), streak=streak(moves.change), change_percentile=rank, change_years=years,
        levels=tuple(x for n in span.levels if (x := _level(table, n, shift(when, -n, freq)))),
        moves=tuple(Move(n, _total(moves.change, n), _total(moves.normal, n)) for n in span.moves),
        shift=_normal_shift(s, freq, spec), extreme=_extreme(s, table, freq, restated), low=_low(s, table, pace, spec, freq),
    )


def _pace(change: pd.Series, when: pd.Timestamp, freq: str) -> float | None:
    """MMbbl over four weeks or a month, as kb/d."""
    n = SPANS[freq].month
    total = _total(change, n)
    return None if total is None else 1000 * total / (when - shift(when, -n, freq)).days


def _total(change: pd.Series, periods: int) -> float | None:
    """The sum over the last periods, or None if any of them is missing."""
    return _f(change.tail(periods).sum(min_count=periods))


def _level(table: pd.DataFrame, periods: int, date: pd.Timestamp) -> Level | None:
    if date not in table.index:
        return None
    row = table.loc[date]
    return Level(periods, date, float(row["value"]), _f(row["deviation_pct"]), _f(row["percentile"]), _f(row["robust_z"]))


def _change_rank(change: pd.Series, freq: str = "W") -> tuple[float | None, int]:
    """Where the latest change ranks among all earlier years' changes at this time of year.

    Weekly changes are also compared with the two weeks on either side.
    """
    change = change.dropna()
    if change.empty:
        return None, 0
    slots, window, least = _slot(change.index, freq), *((2, 25) if freq == "W" else (0, 10))
    apart = np.abs(slots - slots[-1])
    near = (np.minimum(apart, SPANS[freq].year - apart) <= window) & (change.index.year < change.index[-1].year)
    earlier = change[near]
    if len(earlier) < least:
        return None, 0
    last = change.iloc[-1]
    return float(100 * ((earlier < last).mean() + 0.5 * (earlier == last).mean())), int(earlier.index.year.nunique())


def _slot(index: pd.DatetimeIndex, freq: str) -> np.ndarray:
    return index.month.to_numpy() if freq == "M" else season_week(index)


def _same_slot(s: pd.Series, freq: str) -> pd.Series:
    """One value a year at the time of year of the last observation, this year included. The index is the year."""
    slots = _slot(s.index, freq)
    here = s[slots == slots[-1]]
    return here.groupby(here.index.year).mean()


def behind_average(s: pd.Series, spec: Spec = Spec(), freq: str = "W") -> tuple[YearBehind, ...]:
    """The years that make up the average for the last period, newest first. Their mean is the average of :func:`seasonal_table`."""
    s = s.dropna()
    slots, last = _slot(s.index, freq), s.index[-1]
    here = s[(slots == slots[-1]) & (s.index.year < last.year) & (s.index.year >= last.year - spec.years)]
    if spec.exclude_pandemic:
        here = here[~in_pandemic(here.index)]
    return tuple(YearBehind(int(y), float(v.mean()), tuple(v.index)) for y, v in reversed([*here.groupby(here.index.year)]))


def _normal_shift(s: pd.Series, freq: str, spec: Spec = Spec()) -> Shift | None:
    """The last five full years against the five before. If the pandemic is left out of normal, it is left out here too."""
    year, full = s.index[-1].year, 50 if freq == "W" else 12
    by_year = s.groupby(s.index.year).agg(["mean", "count"])
    known = by_year[by_year["count"] >= full]["mean"]
    recent, earlier = known.reindex(range(year - 5, year)), known.reindex(range(year - 10, year - 5))
    if recent.isna().any() or earlier.isna().any() or abs(earlier.mean()) < 1e-9:
        return None
    then = _same_slot(s, freq).reindex(range(year - 10, year - 5))
    if spec.exclude_pandemic:
        # 2020 then has a winter only, and 2021 an autumn only. So each week is averaged over its five years first, or the season would pass for a shift.
        kept = s[~in_pandemic(s.index)]
        table = kept.groupby([_slot(kept.index, freq), kept.index.year]).mean().unstack()
        recent, earlier = (table.reindex(columns=range(y, y + 5)).mean(axis=1) for y in (year - 5, year - 10))
        then = table.loc[_slot(s.index, freq)[-1]].reindex(range(year - 10, year - 5)).dropna()
    against = 100 * (s.iloc[-1] / then.mean() - 1) if then.notna().all() and then.mean() > 1e-9 else None
    return Shift(float(100 * (recent.mean() / earlier.mean() - 1)), float(recent.mean()), float(earlier.mean()), _f(against))


def _extreme(s: pd.Series, table: pd.DataFrame, freq: str, restated: tuple[Restated, ...] = (), least: int = 10) -> Extreme | None:
    """How far back to go for a lower level at this time of year, or for a higher one if stocks are above average.

    A year before EIA changed what it counts is lower if its published level is, or its level on
    today's basis. So "the lowest since" holds for the figures in the table and for the oil itself.
    """
    now, gap = s.iloc[-1], table["deviation"].iloc[-1]
    earlier, alike = (_same_slot(x, freq).iloc[:-1] for x in (s, like_for_like(s, restated)))
    if len(earlier) < least or np.isnan(gap):
        return None
    beyond = earlier[(earlier < now) | (alike < now)] if gap < 0 else earlier[(earlier > now) | (alike > now)]
    return Extreme("low" if gap < 0 else "high", int(beyond.index[-1]) if len(beyond) else None, int(earlier.index[0]))


def _low(s: pd.Series, table: pd.DataFrame, pace: float | None, spec: Spec, freq: str) -> Low:
    """When stocks would meet the low for the time of year they would then be in, if the recent pace continued."""
    span, name, level, low = SPANS[freq], f"{spell(spec.years)}-year low", s.iloc[-1], table["min"].iloc[-1]
    if np.isnan(low):
        return Low(None, None, None, f"There are too few earlier years to define a {name}.")
    if level < low:
        return Low(0, None, float(low), f"Stocks are already below the {name} for this {span.noun}.")
    if pace is None or pace >= 0:
        return Low(None, None, None, "Stocks are not falling.")
    ahead = pd.DatetimeIndex([shift(s.index[-1], i + 1, freq) for i in range(span.ahead)])
    lows = usual_before(s, ahead, freq, spec)["min"].to_numpy(dtype=float)
    days = np.asarray((ahead - s.index[-1]).days)
    hit = np.flatnonzero(level + pace / 1000 * days <= lows)
    if not len(hit):
        return Low(None, None, None, f"At this pace stocks would stay above the {name} for the next {span.ahead} {span.noun}s.")
    first = int(hit[0])
    stretch = "average pace of the last four weeks" if freq == "W" else "pace of the last month"
    return Low(int(days[first]), ahead[first], float(lows[first]), f"If the {stretch} continued. This is arithmetic, not a forecast.")


def same_week(s: pd.Series, at: pd.Timestamp | None = None, years: int = 15, spec: Spec = Spec(), freq: str = "W", restated: tuple[Restated, ...] = ()) -> pd.DataFrame:
    """The same week, or month, in earlier years and what followed. The first row is the period asked for.

    ``after_4`` and ``after_8`` are the changes over the next four and eight weeks, or one and two
    months. What followed is shown only where it was published before ``s`` ends, so a point-in-time
    view does not leak. ``left_out`` marks the years that ``spec`` leaves out of what is normal.
    No change is worked out across a date on which EIA changed what it counts.
    """
    s, span = s.dropna(), SPANS[freq]
    table, change = seasonal_table(s, freq, spec), _steps(s, freq, restated)
    known = s.index[s.index <= at] if at is not None else s.index
    when = known[-1]
    slots = pd.Series(_slot(s.index, freq), index=s.index)
    match = s.index[(slots == slots[when]) & (s.index <= when) & (s.index.year > when.year - years - 1)]
    one_each = pd.Series(match, index=match.year).groupby(level=0).last()
    skipped = in_pandemic(pd.DatetimeIndex(one_each)) if spec.exclude_pandemic else np.zeros(len(one_each), dtype=bool)

    def after(d: pd.Timestamp, months: int) -> float | None:
        end = shift(d, months * span.month, freq)
        return None if any(d < r.date <= end for r in restated) else _f(s.get(end, np.nan) - s[d])

    rows = [{
        "year": int(y), "date": d, "level": float(s[d]), "deviation_pct": _f(table.deviation_pct.get(d)), "change": _f(change.get(d)),
        "after_4": after(d, 1), "after_8": after(d, 2), "left_out": bool(skip),
    } for (y, d), skip in zip(one_each.items(), skipped)]
    return pd.DataFrame(rows).sort_values("year", ascending=False, ignore_index=True)


def percent_of_normal(s: pd.Series, at: pd.Timestamp | None = None, spec: Spec = Spec(), freq: str = "W") -> dict:
    """A seasonal chart restated as percent above or below the average, so regions of any size share a scale."""
    c = seasonal_chart(s, freq, at, spec)
    avg = np.array([np.nan if v is None else v for v in c["avg"]], dtype=float)
    out = {"slots": c["slots"], "dates": c["dates"], "year": c["year"]}
    for name in ("current", "previous", "min", "max"):
        line = np.array([np.nan if v is None else v for v in c[name]], dtype=float)
        with np.errstate(all="ignore"):
            out[name] = [None if not np.isfinite(x) else float(x) for x in 100 * (line / avg - 1)]
    return out


def _f(x) -> float | None:
    return None if x is None or pd.isna(x) else float(x)
