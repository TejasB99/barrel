"""Prices that EIA publishes once a month or once a week, as context for the daily board.

They measure something else than a spot price: what the first buyer paid for crude at the lease, and what drivers pay at
the pump. So they stand apart from the daily prices, and no spread, crack or forecast uses them.

The public edition has no daily prices. There these averages are the whole board, with two more kinds: EIA's wholesale averages
for the country (``outlook_prices``), and regular gasoline and diesel at the pump in every region.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from ..core.taxonomy import DataClass, product_name, region_name
from ..core.units import convert_price
from ..store.repo import Repo, series_key
from . import outlook_prices as O
from .seasonality import snapshot


@dataclass(frozen=True)
class Price:
    id: str
    name: str
    key: str
    base: str                       # key of the price it is compared with


@dataclass(frozen=True)
class Table:
    id: str
    name: str
    row_name: str                   # what each row is
    freq: str
    unit: str                       # as EIA publishes it
    base_name: str
    note: str
    prices: tuple[Price, ...]


def _lease(product: str, region: str) -> str:
    return series_key("M", "price_first_purchase", product, region)


def _pump(grade: str, region: str) -> str:
    return series_key("W", "price_retail", f"RETAIL_{grade}", region)


_STREAMS = (("LLS", "P3"), ("HLS", "P3"), ("MARS", "P3"), ("WTI", "P3"), ("WTS", "P3"), ("WYOMING_SWEET", "P4"), ("ANS", "P5"), ("KERN_RIVER", "P5"), ("MIDWAY_SUNSET", "P5"))
TABLES = (
    Table("lease", "Crude at the lease", "Crude stream", "M", "$/bbl", "WTI at the lease",
          "The average that the first buyer paid in the month, at the place of production. It is not a spot price at a hub.",
          (*(Price(s, product_name(s), _lease(s, r), _lease("WTI", "P3")) for s, r in _STREAMS), Price("CRUDE", "All US crude", _lease("CRUDE", "US"), _lease("WTI", "P3")))),
    Table("premium", "Premium gasoline at the pump", "Region", "W", "$/gal", "Regular",
          "Average prices on Monday, with taxes. They do not say how much premium gasoline is sold.",
          tuple(Price(r, "California" if r == "SCA" else region_name(r), _pump("PREMIUM", r), _pump("REGULAR", r)) for r in ("US", "P1", "P2", "P3", "P4", "P5", "SCA"))),
)

_WHOLESALE = {a.key: a.id for a in O.AVERAGES.values()}
_REGIONS = ("US", "P1", "P1A", "P1B", "P1C", "P2", "P3", "P4", "P5", "SCA")


def _at_the_pump(id: str, name: str, grade: str) -> Table:
    return Table(id, name, "Region", "W", "$/gal", "US average", "Average prices on Monday, with taxes. EIA asks a sample of filling stations every week.",
                 tuple(Price(r, "California" if r == "SCA" else region_name(r), _pump(grade, r), _pump(grade, "US")) for r in _REGIONS))


#: The tables that only the public edition shows, because it has no spot prices.
PUBLIC_TABLES = (
    Table("wholesale", "US wholesale averages", "Average for the United States", "M", "$/bbl", "Crude, cost to refiners",
          "One average for the whole country and the whole month, from EIA's outlook. It is not a price at a hub. The gap to crude is a gross margin: it leaves out all costs of refining.",
          tuple(Price(a.id, a.name, a.key, O.AVERAGES["CRUDE"].key) for a in O.AVERAGES.values())),
    *TABLES,
    _at_the_pump("regular", "Regular gasoline at the pump", "REGULAR"), _at_the_pump("diesel", "Diesel at the pump", "DIESEL"),
)


def tables(repo: Repo) -> tuple[Table, ...]:
    """The tables of this edition."""
    return PUBLIC_TABLES if repo.edition == "public" else TABLES


def class_of(repo: Repo, price: Price, period: pd.Timestamp) -> DataClass:
    """EIA collects these prices, except for the newest wholesale averages, which it estimates."""
    return O.class_of(repo, _WHOLESALE[price.key], period) if price.key in _WHOLESALE else DataClass.REPORTED


def _values(repo: Repo, table: Table, key: str, unit: str) -> pd.Series:
    """One series in the unit asked for. Of an average in EIA's outlook, only the months before its forecast."""
    if key not in _WHOLESALE:
        return convert_price(repo.get(key), table.unit, unit)
    s, issued = O.series(repo, _WHOLESALE[key], unit), O.issued(repo)
    return s if issued is None else s[s.index < issued.to_period("M").start_time]


@dataclass(frozen=True)
class Shown:
    price: Price
    stats: dict                     # against the same month or week of earlier years, from ``seasonality.snapshot``
    base: float | None              # the price it is compared with, in the same period. None for that price itself
    over: dict                      # this price less that one, against the same month or week of earlier years. Empty for that price itself
    since: pd.Timestamp


def rows(repo: Repo, table: Table, unit: str | None = None) -> list[Shown]:
    """Every price of the table for its newest period. A price that EIA has not published for that period is left out."""
    held = {key: _values(repo, table, key, unit or table.unit) for p in table.prices for key in (p.key, p.base)}
    known = [p for p in table.prices if len(held[p.key])]
    newest = max((held[p.key].index[-1] for p in known), default=None)
    out = []
    for p in known:
        s, base = held[p.key], held[p.base]
        if s.index[-1] == newest:
            compared = p.key != p.base and newest in base.index
            out.append(Shown(p, snapshot(s, table.freq), float(base[newest]) if compared else None, snapshot(s - base, table.freq) if compared else {}, s.index[0]))
    return out
