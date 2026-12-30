"""Seasonal comparison: averages, ranges, percentiles, z-scores, streaks.

Weekly dates are mapped to 52 fixed positions in the year (``season_week``), so week 53
and leap years never create a gap. History always means *earlier years only*. Nothing
here can look past the observation it describes.

Two kinds of comparison are used on purpose:

* The **five-year average and range** compare the same week in each earlier year. This is
  the convention traders know.
* **Percentiles and z-scores** also pool the neighbouring weeks, because five values are
  too few to rank against. The default is two weeks either side: 25 values.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..core.calendar import season_week

#: Demand collapsed and then recovered unevenly. Users can leave this out of the history.
PANDEMIC = (pd.Timestamp("2020-03-13"), pd.Timestamp("2021-06-30"))
MAD_TO_SIGMA = 1.4826
#: Decimals that count when two figures are ranked. The same rise of 632 thousand barrels can arrive as 0.632 or as
#: 0.6319999999999997 million, depending on how it was added up. It must still count as a tie.
TIE_DIGITS = 9


@dataclass(frozen=True)
class Spec:
    """How to build the seasonal history."""

    years: int = 5
    pool: int = 2                       # neighbouring weeks pooled for ranks (weekly data only)
    exclude_pandemic: bool = False

    @property
    def min_years(self) -> int:
        return max(3, int(np.ceil(self.years * 0.6)))


def _slots(freq: str) -> int:
    return 12 if freq == "M" else 52


def _positions(index: pd.DatetimeIndex, freq: str) -> np.ndarray:
    """Position on a continuous calendar with a fixed number of slots per year."""
    slot = index.month.to_numpy() if freq == "M" else season_week(index)
    year = index.year.to_numpy()
    return year * _slots(freq) + slot - 1


def in_pandemic(index: pd.DatetimeIndex) -> np.ndarray:
    """True for the dates that ``Spec.exclude_pandemic`` leaves out of the history."""
    return np.asarray((index >= PANDEMIC[0]) & (index <= PANDEMIC[1]))


def _history(s: pd.Series, freq: str, spec: Spec, pool: int, rows: slice = slice(None)) -> np.ndarray:
    """One row per observation, one column per earlier comparable value (NaN if absent). ``rows`` limits the result."""
    n, pos = _slots(freq), _positions(s.index, freq)
    known = s.notna().to_numpy()
    if spec.exclude_pandemic:
        known = known & ~in_pandemic(s.index)
    lo = int(pos.min()) - n * spec.years - pool
    size = int(pos.max()) - lo + 1
    # Two dates can share a slot in a 53-week year. Their mean stands for the slot.
    number = np.bincount(pos[known] - lo, minlength=size)
    line = np.full(size, np.nan)
    np.divide(np.bincount(pos[known] - lo, weights=s.to_numpy(dtype=float)[known], minlength=size), number, out=line, where=number > 0)
    offsets = np.array([n * k - j for k in range(1, spec.years + 1) for j in range(-pool, pool + 1)])
    return line[(pos[rows] - lo)[:, None] - offsets[None, :]]


#: Pooled percentiles that every seasonal figure carries.
_LEVELS = {"p10": 10, "p25": 25, "p50": 50, "p75": 75, "p90": 90}


def seasonal_table(s: pd.Series, freq: str = "W", spec: Spec = Spec()) -> pd.DataFrame:
    """Seasonal statistics for every observation in ``s``.

    Columns: value, avg, min, max (same week, earlier years), p10, p25, p50, p75, p90
    (pooled), deviation, deviation_pct, percentile, z, robust_z, years.
    """
    s = s.dropna()
    if s.empty:
        return pd.DataFrame(columns=["value", "avg", "min", "max", *_LEVELS, "deviation", "deviation_pct", "percentile", "z", "robust_z", "years"])
    return pd.DataFrame(_statistics(s, freq, spec), index=s.index)


def _statistics(s: pd.Series, freq: str, spec: Spec, rows: slice = slice(None)) -> dict[str, np.ndarray]:
    """The columns of :func:`seasonal_table` as arrays, for all observations or only the chosen ``rows``."""
    same = _history(s, freq, spec, 0, rows)
    pooled = same if freq == "M" or spec.pool == 0 else _history(s, freq, spec, spec.pool, rows)
    count = np.sum(~np.isnan(same), axis=1)
    ok = count >= spec.min_years
    v = s.to_numpy(dtype=float)[rows]
    out = {"value": v}
    with np.errstate(all="ignore"):
        filled = np.where(ok[:, None], same, np.nan)
        out["avg"], out["min"], out["max"] = _quiet(np.nanmean, filled), _quiet(np.nanmin, filled), _quiet(np.nanmax, filled)
        ranks = np.where(ok[:, None], pooled, np.nan)
        out.update(zip(_LEVELS, row_percentiles(ranks, tuple(_LEVELS.values()))))
        out["deviation"] = v - out["avg"]
        out["deviation_pct"] = np.where(np.abs(out["avg"]) > 1e-9, 100 * out["deviation"] / np.abs(out["avg"]), np.nan)
        size = np.sum(~np.isnan(ranks), axis=1)
        others, own = np.round(ranks, TIE_DIGITS), np.round(v, TIE_DIGITS)[:, None]
        below = np.nansum(others < own, axis=1) + 0.5 * np.nansum(others == own, axis=1)
        out["percentile"] = np.where(size > 0, 100 * below / np.maximum(size, 1), np.nan)
        sd = _quiet(lambda a, axis: np.nanstd(a, axis=axis, ddof=1), ranks)
        out["z"] = np.where(sd > 0, (v - _quiet(np.nanmean, ranks)) / sd, np.nan)
        mad = row_percentiles(np.abs(ranks - out["p50"][:, None]), (50,))[0] * MAD_TO_SIGMA
        out["robust_z"] = np.where(mad > 0, (v - out["p50"]) / mad, np.nan)
    out["years"] = count
    return out


def row_percentiles(a: np.ndarray, q: tuple[float, ...]) -> np.ndarray:
    """Percentiles of each row, ignoring missing values. Same result as ``np.nanpercentile``, about 50 times faster."""
    ordered = np.sort(a, axis=1)                       # NaN sorts to the end
    n = np.sum(~np.isnan(a), axis=1)
    rows, out = np.arange(len(a)), np.full((len(q), len(a)), np.nan)
    for i, level in enumerate(q):
        rank = np.maximum(n - 1, 0) * level / 100
        lo = np.floor(rank).astype(int)
        hi = np.minimum(lo + 1, np.maximum(n - 1, 0))
        value = ordered[rows, lo] + (rank - lo) * (ordered[rows, hi] - ordered[rows, lo])
        out[i] = np.where(n > 0, value, np.nan)
    return out


def _quiet(fn, a: np.ndarray) -> np.ndarray:
    """Apply ``fn`` along rows without warnings for rows that are entirely missing."""
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return fn(a, axis=1)


def snapshot(s: pd.Series, freq: str = "W", at: pd.Timestamp | None = None, spec: Spec = Spec()) -> dict[str, float | int | str | None]:
    """Everything the interface shows for one series on one date."""
    s = s.dropna()
    if at is not None:
        s = s[s.index <= pd.Timestamp(at)]
    if s.empty:
        return {}
    recent = s.tail(_slots(freq) * (spec.years + 2) + 8)          # enough history for the last date
    row = {k: v[0] for k, v in _statistics(recent, freq, spec, slice(-1, None)).items()}
    values, position = recent.to_numpy(dtype=float), _positions(recent.index, freq)
    year_ago = values[position == position[-1] - _slots(freq)]
    lag = 1 if freq == "M" else 4
    out: dict[str, float | int | str | None] = {k: _f(x) for k, x in row.items() if k != "years"}
    out.update(
        date=f"{s.index[-1]:%Y-%m-%d}", years=int(row["years"]),
        previous=_f(values[-2]) if len(s) > 1 else None, change=_f(values[-1] - values[-2]) if len(s) > 1 else None,
        change_4=_f(values[-1] - values[-1 - lag]) if len(s) > lag else None,
        yoy=_f(values[-1] - year_ago.mean()) if len(year_ago) else None, streak=streak(s.diff()),
    )
    return out


def _f(x) -> float | None:
    return None if x is None or pd.isna(x) else float(x)


def year_on_year(s: pd.Series, freq: str) -> pd.Series:
    """Change from the same slot a year earlier."""
    pos = _positions(s.index, freq)
    by_pos = pd.Series(s.to_numpy(), index=pos).groupby(level=0).mean()
    return pd.Series(s.to_numpy() - by_pos.reindex(pos - _slots(freq)).to_numpy(), index=s.index)


def streak(change: pd.Series) -> int:
    """Consecutive builds (positive) or draws (negative), counting back from the last period."""
    signs = np.sign(change.dropna().to_numpy())
    if not len(signs) or signs[-1] == 0:
        return 0
    run = 0
    for x in signs[::-1]:
        if x != signs[-1]:
            break
        run += 1
    return int(run * signs[-1])


def usual_before(s: pd.Series, days: pd.DatetimeIndex, freq: str = "W", spec: Spec = Spec()) -> pd.DataFrame:
    """What earlier years make of dates that may still be to come: avg, min, max, and the pooled percentiles.

    The rules are those of :func:`seasonal_table`, so a point on a line and the band behind it always agree.
    """
    s, rows = s.dropna(), slice(-len(days), None)
    asked = pd.concat([s, pd.Series(np.nan, index=days)])
    same = _history(asked, freq, spec, 0, rows)
    pooled = same if freq == "M" or spec.pool == 0 else _history(asked, freq, spec, spec.pool, rows)
    ok = (np.sum(~np.isnan(same), axis=1) >= spec.min_years)[:, None]
    same, pooled = np.where(ok, same, np.nan), np.where(ok, pooled, np.nan)
    out = {"avg": _quiet(np.nanmean, same), "min": _quiet(np.nanmin, same), "max": _quiet(np.nanmax, same)}
    out.update(zip(_LEVELS, row_percentiles(pooled, tuple(_LEVELS.values()))))
    return pd.DataFrame(out, index=days)


def _by_slot(s: pd.Series, freq: str) -> pd.DataFrame:
    """One row per slot, one column per year."""
    slot = s.index.month.to_numpy() if freq == "M" else season_week(s.index)
    return pd.DataFrame({"year": s.index.year, "slot": slot, "value": s.to_numpy()}).groupby(["slot", "year"])["value"].mean().unstack().reindex(range(1, _slots(freq) + 1))


def seasonal_chart(s: pd.Series, freq: str = "W", at: pd.Timestamp | None = None, spec: Spec = Spec(), lines: int = 10) -> dict:
    """Lines and bands for a seasonal chart of the year that contains ``at``.

    The band covers the whole year, including weeks that have not happened yet, and uses
    only years before it. ``years`` holds the line of each of the last ``lines`` years.
    Leaving out the pandemic changes what counts as normal. It never hides what was reported.
    """
    s = s.dropna()
    at = pd.Timestamp(at) if at is not None else s.index[-1]
    s = s[s.index <= at]
    n, year, grid = _slots(freq), at.year, _by_slot(s, freq)
    past = _by_slot(s[~in_pandemic(s.index)], freq) if spec.exclude_pandemic else grid
    def band(years: int, of: pd.DataFrame = past) -> pd.DataFrame:
        return of[[y for y in of.columns if year - years <= y < year]]
    def of(part: pd.DataFrame, statistic: str, years: int) -> list:
        """As in :func:`seasonal_table`: no average and no range where fewer than three in five years are known."""
        return _list(getattr(part, statistic)(axis=1).where(part.notna().sum(axis=1) >= Spec(years=years).min_years))
    ref, ten = band(spec.years), band(10)
    line = lambda y: _list(grid[y]) if y in grid else [None] * n
    current = line(year)
    if len(s) and s.index[-1].year == year:
        # In a year with 53 Fridays two weeks share the last place. The line ends with the last report itself, as the figures beside the chart do, and not with the mean of both.
        current[int(_positions(s.index[-1:], freq)[0] % n)] = round(float(s.iloc[-1]), 4)
    return {
        "slots": list(range(1, n + 1)),
        "dates": [f"{d:%Y-%m-%d}" for d in slot_dates(year, freq)],
        "year": year, "current": current, "previous": line(year - 1),
        "avg": of(ref, "mean", spec.years), "min": of(ref, "min", spec.years), "max": of(ref, "max", spec.years),
        "min10": of(ten, "min", 10), "max10": of(ten, "max", 10),
        "history_years": [int(y) for y in ref.columns], "years": {str(int(y)): _list(grid[y]) for y in band(lines, grid).columns},
    }


def slot_dates(year: int, freq: str) -> pd.DatetimeIndex:
    """One date in each slot of a year, in order."""
    if freq == "M":
        return pd.date_range(f"{year}-01-01", periods=12, freq="ME")
    return pd.date_range(f"{year}-01-04", periods=52, freq="7D")


def _list(s: pd.Series) -> list[float | None]:
    return [None if pd.isna(x) else round(float(x), 4) for x in s]
