"""Turn raw EIA observations into BARREL's normalised tables.

Native values are kept next to normalised ones, so any number on screen can be
traced back to exactly what EIA published.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from ..connectors.eia_bulk import SeriesMeta
from ..core.taxonomy import COMPONENTS, Kind

UNIT_ALIASES = {
    "mbbl": "kb", "mbbl/d": "kb/d", "%": "%", "$/gal": "$/gal", "$/bbl": "$/bbl", "days": "days", "percent": "%",
    "d": "°API",            # EIA's code for degrees
}
MOVE_AND_TRADE = {"move_all", "move_pipeline", "move_marine", "move_rail", "imports_from", "exports_to"}
TRADE = {"imports_from", "exports_to"}


@dataclass(frozen=True)
class MapRow:
    freq: str
    component: str
    product: str
    region: str
    partner: str
    series_id: str
    units: str
    name: str
    ended: bool = False         # EIA had stopped adding to it before last year when the map was made. It holds history only

    @property
    def key(self) -> str:
        return series_key(self.freq, self.component, self.product, self.region, self.partner)


def series_key(freq: str, component: str, product: str, region: str, partner: str = "") -> str:
    """BARREL's identifier for a series, for example ``W.stocks_end.DISTILLATE.P1``."""
    base = f"{freq}.{component}.{product}.{region}"
    return f"{base}.{partner}" if partner else base


def load_map(path: Path) -> list[MapRow]:
    with path.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    newest: dict[str, int] = {}
    for r in rows:
        newest[r["freq"]] = max(newest.get(r["freq"], 0), int(r["end"][:4]))
    return [MapRow(r["freq"], r["component"], r["product"], r["region"], r["partner"], r["series_id"], r["units"], r["name"],
                   ended=int(r["end"][:4]) < newest[r["freq"]] - 1) for r in rows]


def kind_of(component: str) -> Kind:
    if component in COMPONENTS:
        return COMPONENTS[component].kind
    if component in MOVE_AND_TRADE:
        return Kind.FLOW
    if component.startswith("price"):
        return Kind.PRICE
    raise KeyError(f"No kind defined for component {component!r}")


def normalise_values(value: np.ndarray, kind: Kind, unit: str, freq: str, periods: pd.DatetimeIndex) -> tuple[np.ndarray, str]:
    """Native values to normalised values and unit. Missing stays missing."""
    if kind is Kind.STOCK:
        if unit != "kb":
            raise ValueError(f"unexpected stock unit {unit!r}")
        return value / 1000.0, "MMbbl"
    if kind in {Kind.FLOW, Kind.CAPACITY}:
        if unit == "kb/d":
            return value, "kb/d"
        if unit == "kb" and freq == "M":
            return value / periods.days_in_month.to_numpy(dtype=float), "kb/d"
        raise ValueError(f"unexpected flow unit {unit!r} at frequency {freq!r}")
    return value, unit


def published_values(value: np.ndarray, unit: str, unit_native: str, periods: pd.DatetimeIndex) -> np.ndarray:
    """The way back: normalised values as the source published them. Its figures in thousand barrels have three decimals at most, so this is exact."""
    if unit == unit_native:
        return value
    return np.round(value * (1000.0 if unit == "MMbbl" else periods.days_in_month.to_numpy(dtype=float)), 3)


def build_tables(rows: list[MapRow], obs: pd.DataFrame, meta: dict[str, SeriesMeta]) -> tuple[pd.DataFrame, pd.DataFrame, list[dict]]:
    """Return (series dimension, observations, schema-drift findings). A finding marked ``lost`` leaves its series out."""
    drift: list[dict] = []

    def note(row: MapRow, issue: str, lost: bool = True) -> None:
        drift.append({"key": row.key, "component": row.component, "series_id": row.series_id, "issue": issue, "lost": lost, "ended": row.ended})

    grouped = {sid: g for sid, g in obs.groupby("source_series_id", sort=False)}
    dims, frames = [], []
    seen: set[str] = set()
    for row in rows:
        m = meta.get(row.series_id)
        if m is None:
            note(row, "missing from source")
            continue
        if m.units.lower() != row.units.lower():
            note(row, f"units changed: {row.units} -> {m.units}")
            continue
        if m.name != row.name:
            note(row, f"renamed: {row.name} -> {m.name}", lost=False)
        if row.key in seen:
            note(row, "duplicate mapping ignored", lost=False)
            continue
        seen.add(row.key)
        g = grouped.get(row.series_id)
        if g is None:
            note(row, "no observations")
            continue
        kind = kind_of(row.component)
        unit = UNIT_ALIASES.get(m.units.lower(), m.units)
        periods = pd.DatetimeIndex(g["period"])
        native = g["value"].to_numpy(dtype=float)
        norm, norm_unit = normalise_values(native, kind, unit, row.freq, periods)
        frames.append(pd.DataFrame({
            "key": row.key, "period": periods, "native": native, "value": norm, "flag": g["flag"].to_numpy(),
        }))
        dims.append({
            "key": row.key, "freq": row.freq, "component": row.component, "product": row.product, "region": row.region,
            "partner": row.partner, "kind": kind.value, "unit": norm_unit, "unit_native": unit,
            "source": "EIA", "source_series_id": row.series_id, "source_name": m.name,
            "start": periods.min(), "end": periods.max(), "n": len(g), "source_updated": m.last_updated,
        })
    series = pd.DataFrame(dims)
    table = pd.concat(frames, ignore_index=True)
    return series, table, drift
