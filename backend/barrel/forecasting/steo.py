"""EIA's own outlook in BARREL's definitions, to show beside the forward balance.

The Short-Term Energy Outlook (STEO) comes out once a month. Its history matches the monthly
balance to within rounding for every line below, checked month by month from 2018. Net
imports appear as one line because STEO does not split them.

BARREL stores only the latest issue. So the outlook is hidden for any date before that issue
came out, and its past accuracy cannot be measured here.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from ..core.calendar import EASTERN
from ..store.repo import Repo
from .features import read_optional

NET_IMPORTS = "net_imports"
#: Signed STEO codes behind each line. Flows are in million barrels a day, stocks in million barrels.
_US: dict[str, dict[str, tuple[str, ...]]] = {
    "GASOLINE": {"refinery_production": ("MGROPUS", "-MBRIPUS", "-EORIPUS"), "ethanol_blended": ("EORIPUS",), "adjustments": ("MGFPPUSX", "MBFPPUSX"),
                 "product_supplied": ("MGTCPUSX",), NET_IMPORTS: ("MGTNIPUS",), "stocks_end": ("MGTSPUS",)},
    "DISTILLATE": {"refinery_production": ("DFROPUS",), "product_supplied": ("DFTCPUS",), NET_IMPORTS: ("DFNIPUS",), "stocks_end": ("DFPSPUS",)},
    "JET": {"refinery_production": ("JFROPUS",), "product_supplied": ("JFTCPUS",), NET_IMPORTS: ("JFNIPUS",), "stocks_end": ("JFPSPUS",)},
    "CRUDE": {"field_production": ("COPRPUS",), "refinery_inputs": ("CORIPUS",), NET_IMPORTS: ("CONIPUS",), "transfers": ("COTRPUS",), "adjustments": ("COUNPUS",),
              "stocks_end": ("COSXPUS", "COSQPUS"), "stocks_commercial": ("COSXPUS",)},
}
_PADD_STOCKS = {"GASOLINE": "MGTSPP", "DISTILLATE": "DFPSPP"}
#: Every code behind a line. A refresh checks that these are there.
CODES = frozenset({t.lstrip("-") for lines in _US.values() for terms in lines.values() for t in terms} | {f"{code}{n}" for code in _PADD_STOCKS.values() for n in range(1, 6)})


@dataclass
class Outlook:
    """STEO values by balance line, in kb/d and MMbbl. ``reason`` says why there are none."""

    values: dict[str, pd.Series] = field(default_factory=dict)
    codes: dict[str, tuple[str, ...]] = field(default_factory=dict)
    issued: pd.Timestamp | None = None
    reason: str | None = None


def lines_for(product: str, region: str) -> dict[str, tuple[str, ...]]:
    """The STEO codes behind each line that EIA publishes for this product and region."""
    if region == "US":
        return _US.get(product, {})
    return {"stocks_end": (f"{_PADD_STOCKS[product]}{region[1]}",)} if product in _PADD_STOCKS else {}


def outlook(repo: Repo, product: str, region: str) -> Outlook:
    codes = lines_for(product, region)
    if not codes:
        return Outlook(reason="EIA's outlook has no figures for this product in this region.")
    ids = {f"STEO.{code.lstrip('-')}.M" for terms in codes.values() for code in terms}
    series, values = read_optional(repo, "steo_series"), read_optional(repo, "steo_obs", source_series_id=ids)
    if series is None or values is None:
        return Outlook(reason="This dataset does not hold EIA's outlook.")
    updated = pd.to_datetime(series.loc[series["series_id"].isin(ids), "last_updated"], utc=True)
    if updated.empty or updated.isna().all():
        return Outlook(reason="This dataset does not hold EIA's outlook for this product.")
    issued = updated.max()
    if repo.as_of is not None and pd.Timestamp(repo.as_of) < issued:
        day = issued.tz_convert(EASTERN)
        return Outlook(issued=issued, reason=f"BARREL stores only EIA's latest outlook, from {day.day} {day:%B %Y}. It was not out yet on the date you chose.")
    wide = values.pivot_table(index="period", columns="source_series_id", values="value", observed=True)
    out = Outlook(codes=codes, issued=issued)
    for line, terms in codes.items():
        parts = [(-1 if t.startswith("-") else 1) * wide[f"STEO.{t.lstrip('-')}.M"] for t in terms if f"STEO.{t.lstrip('-')}.M" in wide]
        if len(parts) == len(terms):
            total = sum(parts).dropna()
            out.values[line] = total if line.startswith("stocks") else total * 1000
    if "stocks_end" in out.values:
        stocks = out.values["stocks_end"]
        out.values["stock_change"] = (stocks.diff() * 1000 / stocks.index.days_in_month).dropna()
    return out
