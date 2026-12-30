"""Response shapes shared by every router.

The browser's TypeScript types are generated from these models, so a change here is a
compile error there rather than a surprise on screen.
"""

from __future__ import annotations

import math
from typing import Annotated, Any

import pandas as pd
from pydantic import BaseModel, BeforeValidator, ConfigDict

from ..core.taxonomy import DataClass


def _number(x: Any) -> Any:
    """Turn NaN, infinity and pandas missing values into None: missing is never zero."""
    if x is None or x is pd.NaT or x is pd.NA:
        return None
    if isinstance(x, (int, float)) or hasattr(x, "dtype"):
        x = float(x)
        return x if math.isfinite(x) else None
    return x


Number = Annotated[float | None, BeforeValidator(_number)]
#: Stands beside ``data_class`` where the figures of one object are not all of one class, and names the fields that differ: {"actual": "REPORTED"}.
OtherClasses = dict[str, DataClass]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Quantity(Model):
    """One number with everything needed to show it honestly."""

    value: Number
    unit: str
    data_class: DataClass
    ref: str | None = None          # pass to /api/lineage to see where the number came from
    period: str | None = None
    note: str | None = None


class Seasonal(Quantity):
    """A number with its seasonal context."""

    previous: Number = None
    change: Number = None
    change_4: Number = None
    yoy: Number = None
    avg: Number = None
    min: Number = None
    max: Number = None
    deviation: Number = None
    deviation_pct: Number = None
    percentile: Number = None
    z: Number = None
    robust_z: Number = None
    streak: int | None = None
    years: int | None = None


class Line(Model):
    """A time series ready to plot."""

    id: str
    name: str
    unit: str
    data_class: DataClass
    dates: list[str]
    values: list[Number]
    key: str | None = None          # series key, when the line is one published series
    note: str | None = None


def line_from(series: pd.Series, id: str, name: str, unit: str, data_class: DataClass = DataClass.REPORTED, **kw) -> Line:
    return Line(id=id, name=name, unit=unit, data_class=data_class, dates=[f"{d:%Y-%m-%d}" for d in series.index], values=series.tolist(), **kw)
