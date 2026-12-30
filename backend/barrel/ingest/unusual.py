"""New figures that moved far more than their series ever does at this time of year.

A slip in a published table and a real shock look the same from here: a hurricane, a cold snap or a closed refinery
moves a series as far as a misplaced digit does. So this list never stops a refresh. It names the figures that deserve
a second look before anybody trades on them, and each one links to its series.

For each series the newest change is compared with the changes at the same time of year in the ten years before. The
*usual range* holds nine out of ten of those changes. A change is *far outside* when it misses the range by more than
the width of the range, and when it is large enough to matter.
"""

from __future__ import annotations

import pandas as pd

YEARS = 10
#: For each frequency: the longest step between two neighbouring figures, and how far a day may lie from the same date in an earlier year.
STEP_DAYS = {"D": 6, "W": 8, "M": 32}
SEASON_DAYS = {"D": 15, "W": 17, "M": 46}
ENOUGH = 15                 # fewer earlier changes than this do not make a range
#: A smaller change is noise: a single small cargo, or a rounding.
MATTERS = {"MMbbl": 0.25, "kb/d": 20.0, "%": 2.0, "$/bbl": 3.0, "$/gal": 0.10}


def find(series: pd.DataFrame, obs: pd.DataFrame, components: frozenset[str]) -> list[dict]:
    """The newest figures of these components that moved far outside their usual range, the most extreme first."""
    wanted = series[series.component.isin(components) & series.freq.isin(STEP_DAYS)]
    wanted = wanted[wanted.end >= wanted.groupby("freq").end.transform("max") - pd.Timedelta(days=45)].set_index("key")         # a series that ended has no new figure
    recent = obs[(obs.period >= wanted.end.min() - pd.DateOffset(years=YEARS + 1)) & obs.value.notna()] if len(wanted) else obs[:0]
    rows = pd.DataFrame({"at": wanted.index.get_indexer(recent.key), "period": recent.period, "value": recent.value})
    rows = rows[rows["at"] >= 0].sort_values(["at", "period"], ignore_index=True)       # ``at`` is the position of the series in ``wanted``
    of = lambda column, table=None: (wanted[column].map(table) if table else wanted[column]).to_numpy()[rows["at"]]
    by_series = rows.groupby("at", sort=False)
    rows["previous"], step = by_series.value.shift(), by_series.period.diff().dt.days
    rows["change"] = (rows.value - rows.previous).where(step <= of("freq", STEP_DAYS))                          # no change across a hole in the series
    newest = by_series.period.transform("max")
    age = (newest - rows.period).dt.days
    from_date = ((age + 182.6) % 365.25 - 182.6).abs()
    past = rows[(age > 182) & (age < YEARS * 365.25 + 60) & (from_date <= of("freq", SEASON_DAYS)) & rows.change.notna()].groupby("at").change
    usual = pd.DataFrame({"low": past.quantile(0.05), "high": past.quantile(0.95), "n": past.size()})

    now = rows[(rows.period == newest) & rows.change.notna()].join(usual[usual.n >= ENOUGH], on="at", how="inner").reset_index(drop=True)
    now = now.join(wanted.reset_index()[["key", "unit", "source_name"]], on="at")
    width = (now.high - now.low).clip(lower=now.unit.map(MATTERS).fillna(0.0))
    miss = pd.concat([now.low - now.change, now.change - now.high], axis=1).max(axis=1)
    now = now.assign(times=miss / width)[miss > width].sort_values("times", ascending=False)
    return [{"key": r.key, "name": r.source_name, "period": f"{r.period:%Y-%m-%d}", "unit": r.unit, "value": float(r.value), "previous": float(r.previous),
             "change": float(r.change), "usual_low": float(r.low), "usual_high": float(r.high), "earlier_changes": int(r.n)} for r in now.itertuples()]


def in_words(figure: dict) -> str:
    """One line for the output of a refresh."""
    f, digits = figure, 3 if figure["unit"] in {"$/gal", "MMbbl"} else 1
    return (f"{f['key']}, {f['period']}: {f['value']:,.{digits}f} {f['unit']}, a change of {f['change']:+,.{digits}f}. "
            f"At this time of year the change is usually between {f['usual_low']:+,.{digits}f} and {f['usual_high']:+,.{digits}f}")
