"""What is normal for a day of the year, from the years before it.

The published 1991 to 2020 average would let a forecast made in 2016 see four later winters. So
everything that claims to be point-in-time compares the weather with these normals instead.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

FIRST_YEARS = 8                             # years needed before a normal is used
SMOOTHING_DAYS = 31


def day_of_year(days: pd.DatetimeIndex) -> np.ndarray:
    """0 to 364, with 29 February counted as 28 February."""
    doy = days.dayofyear.to_numpy() - 1
    return doy - (days.is_leap_year & (doy >= 59)).astype(int)


def by_year(days: pd.DatetimeIndex, values: np.ndarray, needed: int = 3) -> np.ndarray:
    """Normal for each calendar day, one row for each year, from earlier years only and smoothed over 31 days.

    A day needs ``needed`` earlier years with a value. The first ``FIRST_YEARS`` rows are empty.
    """
    year = days.year.to_numpy() - days[0].year
    table = np.full((year[-1] + 1, 365), np.nan)
    table[year, day_of_year(days)] = values
    weights, half = np.bartlett(SMOOTHING_DAYS + 2)[1:-1], SMOOTHING_DAYS // 2
    weights = weights / weights.sum()
    out = np.full_like(table, np.nan)
    for y in range(FIRST_YEARS, len(table)):
        known = np.sum(~np.isnan(table[:y]), axis=0)
        mean = np.where(known >= needed, np.nansum(table[:y], axis=0) / np.maximum(known, 1), np.nan)
        out[y] = np.convolve(np.r_[mean[-half:], mean, mean[:half]], weights, mode="valid")
    return out
