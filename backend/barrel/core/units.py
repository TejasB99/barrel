"""Unit conversions. One definition each, used everywhere.

Conventions
-----------
* Flows are normalised to thousand barrels per day (kb/d).
* Stocks are normalised to million barrels (MMbbl).
* Monthly flow totals are divided by the actual number of days in that month.
"""

from __future__ import annotations

import calendar
from datetime import date
from typing import overload

import numpy as np
import pandas as pd

GALLONS_PER_BARREL = 42.0
KB_PER_MMBBL = 1000.0
#: Typical volume conversions, barrels per metric tonne. Densities vary by cargo.
BARRELS_PER_TONNE = {"GASOLINE": 8.45, "DISTILLATE": 7.45, "ULSD": 7.45, "JET": 7.88, "CRUDE": 7.33, "RESID": 6.35}


def days_in_month(d: date | pd.Timestamp) -> int:
    """Calendar days in the month containing ``d`` (29 for February in leap years)."""
    return calendar.monthrange(d.year, d.month)[1]


def days_in_months(index: pd.DatetimeIndex) -> np.ndarray:
    return index.days_in_month.to_numpy(dtype=float)


def kb_month_to_kbd(value_kb: float, period: date | pd.Timestamp) -> float:
    """Thousand barrels in a month to thousand barrels per day."""
    return value_kb / days_in_month(period)


def kbd_to_kb(rate_kbd: float, days: float) -> float:
    """Thousand barrels per day sustained for ``days`` to thousand barrels."""
    return rate_kbd * days


def kbd_to_mmbbl(rate_kbd: float, days: float) -> float:
    """A 100 kb/d change for 14 days is 1.4 million barrels."""
    return rate_kbd * days / KB_PER_MMBBL


def kb_to_mmbbl(value_kb: float) -> float:
    return value_kb / KB_PER_MMBBL


@overload
def gal_to_bbl_price(price: float) -> float: ...
@overload
def gal_to_bbl_price(price: pd.Series) -> pd.Series: ...
def gal_to_bbl_price(price):
    """Dollars per gallon to dollars per barrel."""
    return price * GALLONS_PER_BARREL


def bbl_to_gal_price(price):
    """Dollars per barrel to dollars per gallon."""
    return price / GALLONS_PER_BARREL


PRICE_UNITS = ("$/bbl", "$/gal", "c/gal")


def convert_price(value, from_unit: str, to_unit: str):
    """Convert between $/bbl, $/gal and c/gal. Works on scalars, arrays and Series."""
    if from_unit not in PRICE_UNITS or to_unit not in PRICE_UNITS:
        raise ValueError(f"Unknown price unit: {from_unit!r} -> {to_unit!r}. Use one of {PRICE_UNITS}.")
    per_bbl = {"$/bbl": 1.0, "$/gal": GALLONS_PER_BARREL, "c/gal": GALLONS_PER_BARREL / 100.0}
    return value * per_bbl[from_unit] / per_bbl[to_unit]
