"""Validation of a new dataset before it can go live.

Critical checks block publication. Warnings are recorded and shown on the Data &
Methodology page. Whether a check is critical belongs to its rule, so it is the same when
the check passes. Tolerances reflect how EIA publishes: every component is rounded
separately to whole thousand barrels, so an identity with ten terms can miss by a
few thousand barrels without anything being wrong.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from ..core.taxonomy import BALANCE_COMPONENTS, COMPONENTS, PADDS
from ..store.curated import CuratedStore, DatasetBuild, NoCuratedData

BALANCED_PRODUCTS = ("CRUDE", "GASOLINE_FIN", "GASOLINE_BC", "DISTILLATE", "ULSD", "JET", "RESID", "ETHANOL")
ROUNDING_KB = 10.0
#: What the balances, the forecasts and the map read. While EIA still publishes such a series, a dataset without it never goes live.
NEEDED = frozenset({
    *BALANCE_COMPONENTS, "stock_change", "stocks_end", "stocks_commercial", "stocks_spr", "stocks_terminal", "receipts", "shipments", "commercial_imports",
    "utilization", "capacity_operable", "move_all", "move_pipeline", "move_marine", "move_rail", "price_spot"})
LOSS_LIMIT = 0.02           # share of the other series that may be lost with only a warning
KEEPS = 0.97                # share of its rows that a new table must have at least, against the one before


def _wide(obs: pd.DataFrame, series: pd.DataFrame, component: str, products: tuple[str, ...], regions: tuple[str, ...],
          freq: str, column: str = "native") -> pd.DataFrame:
    sel = series[(series.freq == freq) & (series.component == component) & series["product"].isin(products) & series.region.isin(regions)]
    part = obs[obs.key.isin(sel.key)].merge(sel[["key", "product", "region"]], on="key")
    return part.pivot_table(index=["product", "period"], columns="region", values=column, aggfunc="first")


def balance_residuals(series: pd.DataFrame, obs: pd.DataFrame) -> pd.DataFrame:
    """Supply minus disposition minus reported stock change, in kb per month.

    A component EIA did not report for a month contributes nothing to the sum; the
    count of such components is kept so the interface can say so.
    """
    want = [*BALANCE_COMPONENTS, "stock_change"]
    sel = series[(series.freq == "M") & series.component.isin(want) & series["product"].isin(BALANCED_PRODUCTS)
                 & series.region.isin([*PADDS, "US"])]
    part = obs[obs.key.isin(sel.key)].merge(sel[["key", "component", "product", "region"]], on="key")
    wide = part.pivot_table(index=["product", "region", "period"], columns="component", values="native", aggfunc="first")
    for c in want:
        if c not in wide:
            wide[c] = np.nan
    signs = pd.Series({c: COMPONENTS[c].sign for c in BALANCE_COMPONENTS}, dtype=float)
    wide["implied_change"] = (wide[list(BALANCE_COMPONENTS)] * signs).sum(axis=1, min_count=1)
    wide["residual"] = wide["implied_change"] - wide["stock_change"]
    wide["reported_components"] = wide[list(BALANCE_COMPONENTS)].notna().sum(axis=1)
    return wide.reset_index()


def published(build: DatasetBuild, name: str, series: pd.DataFrame, drift: list[dict]) -> None:
    """Is every mapped series still there, in its unit? The loss of a needed series or of many stops the build. Any other loss is a warning with its name."""
    lost = [d for d in drift if d["lost"]]
    needed = [d for d in lost if d["component"] in NEEDED and not d["ended"]]
    total = len(series) + len(lost)
    detail = f"{len(lost)} of {total:,} missing or changed units"
    build.check(f"enough {name}", not needed and len(lost) <= LOSS_LIMIT * total,
                f"{detail}. The balances, the forecasts or the map need {_some(needed)}. Correct the entry in data/reference/eia_series_map.csv" if needed else
                f"{detail}. At most {LOSS_LIMIT:.0%} may be lost")
    build.check(name, not lost, f"{detail}: {_some(lost)}" if lost else detail, critical=False)


def reach(build: DatasetBuild, name: str, series: pd.DataFrame, last: pd.DataFrame, limit: float = 0.01) -> None:
    """Does every series end where it did in the ``last`` dataset, or later? Many that do not mean a damaged file, so they stop the build.
    A few can be figures that EIA took back, so they are a warning with their names, those that BARREL needs first."""
    both = series.merge(last[["key", "end"]], on="key", suffixes=("", "_old"))
    short = both[both.end < both.end_old].sort_values("component", key=lambda c: ~c.isin(NEEDED), kind="stable")
    detail = f"{len(short)} of {len(both):,} end earlier than before"
    names = ", ".join(f"{s.key} (now {s.end:%Y-%m-%d}, before {s.end_old:%Y-%m-%d})" for s in short.head(5).itertuples()) + (f" and {len(short) - 5} more" if len(short) > 5 else "")
    build.check(f"enough {name}", len(short) <= limit * len(both), f"{detail}. At most {limit:.0%} may do so")
    build.check(name, short.empty, f"{detail}: {names}" if len(short) else detail, critical=False)


def _some(drift: list[dict]) -> str:
    return ", ".join(f"{d['key']} ({d['series_id']}, {d['issue']})" for d in drift[:5]) + (f" and {len(drift) - 5} more" if len(drift) > 5 else "")


def outlook_series() -> frozenset[str]:
    """The series of EIA's monthly outlook that the forecasts and the map show."""
    from ..analytics.map_data import BASINS         # here, because only this stage needs them
    from ..forecasting.steo import CODES

    return frozenset(f"STEO.{code}.M" for code in (*CODES, *(code for _, code in BASINS.values())))


def outlook(build: DatasetBuild, obs: pd.DataFrame, last: pd.DataFrame | None) -> None:
    """Is EIA's outlook whole, and does it resemble the ``last`` edition? A readable file can still be damaged."""
    needed = outlook_series()
    now, before = _by_series(obs, needed), _by_series(last, needed) if last is not None else None
    lost = sorted(needed - set(now.index))
    build.check("outlook has every series that BARREL shows", not lost, f"{len(needed) - len(lost)} of {len(needed)} there" + (f". Missing: {', '.join(lost[:8])}" if lost else ""))
    holes = now.index[now.months < (now.end.dt.year - now.start.dt.year) * 12 + now.end.dt.month - now.start.dt.month + 1].tolist()
    build.check("outlook has no missing month", not holes, f"{len(holes)} of {len(now)} series have a gap" + (f": {', '.join(holes[:8])}" if holes else ""))
    if before is None or before.empty:
        return
    both = before.join(now, how="inner", lsuffix="_old")
    ends = both.index[both.end < both.end_old].tolist()
    kept = both.months.sum() / both.months_old.sum() if len(both) else 0.0
    build.check("outlook did not shrink", not ends and kept >= KEEPS,
                f"{kept:.1%} of the months in the last edition" + (f". Ends earlier than before: {', '.join(ends[:8])}" if ends else ""))
    # The limits are wide, because output swings and EIA corrects its history. They catch another unit, a shifted column or zeros.
    span, positive = both.high_old - both.low_old, both.low_old > 0
    floor = (both.low_old / 3).where(positive, both.low_old - span)
    ceiling = (both.high_old * 3).where(positive, both.high_old + span)
    odd = both.index[(both.low < floor) | (both.high > ceiling)].tolist()
    build.check("outlook values are plausible", not odd, f"{len(odd)} of {len(both)} series leave the wide range of the last edition" + (f": {', '.join(odd[:8])}" if odd else ""))
    # EIA sometimes redefines a series for good. That must not block every later edition, so it is a warning.
    shared = _values(obs, needed).merge(_values(last, needed), on=["source_series_id", "period"], suffixes=("", "_old"))
    far = ((shared.value - shared.value_old).abs() > shared.source_series_id.map(span) / 4).groupby(shared.source_series_id).mean()
    moved = far.index[far > 0.05].tolist()
    build.check("outlook repeats the history of the last edition", not moved, f"{len(moved)} of {len(far)} series moved a lot" + (f": {', '.join(moved[:8])}" if moved else ""), critical=False)


def _values(obs: pd.DataFrame, wanted: frozenset[str]) -> pd.DataFrame:
    part = obs[obs.source_series_id.isin(wanted) & obs.value.notna()]
    return part.assign(source_series_id=part.source_series_id.astype(str))[["source_series_id", "period", "value"]]


def _by_series(obs: pd.DataFrame, wanted: frozenset[str]) -> pd.DataFrame:
    return _values(obs, wanted).groupby("source_series_id").agg(
        start=("period", "min"), end=("period", "max"), months=("period", "nunique"), low=("value", "min"), high=("value", "max"))


def reproduced(build: DatasetBuild, obs: pd.DataFrame, path: Path) -> None:
    """Do the figures collected before the first download come out again? A figure that is missing does not."""
    rows = pd.DataFrame(json.loads(path.read_text(encoding="utf-8"))["observations"])
    rows["period"] = pd.to_datetime(rows["period"])
    merged = rows.merge(obs[["key", "period", "native"]], on=["key", "period"], how="left")
    close = (merged.native - merged.value).abs() <= 0.02 * merged.value.abs() + ROUNDING_KB
    build.check("reference figures reproduced", bool(close.all()), f"{int(close.sum())} of {len(merged)} match (2% allowance for later revisions)", critical=False)


def run(build: DatasetBuild, series: pd.DataFrame, obs: pd.DataFrame, drift: list[dict], store: CuratedStore, reference: Path) -> None:
    # --- structure --------------------------------------------------------
    duplicated = int(obs.duplicated(["key", "period"]).sum())
    build.check("no duplicate observations", duplicated == 0, f"{duplicated} duplicates")
    build.report["schema_drift"] = drift[:200]
    published(build, "mapped series still published", series, drift)
    build.check("no schema drift", not drift, f"{len(drift)} findings", critical=False)
    flagged = int((obs.flag != "").sum())
    build.report["flagged_observations"] = flagged
    build.check("missing values kept as missing", not ((obs.flag != "") & obs.native.notna()).any(), f"{flagged} flagged observations")

    # --- never go backwards -----------------------------------------------
    try:
        reach(build, "series end as late as before", series, store.read("series", columns=["key", "end"]))
        build.check("row count did not collapse", len(obs) >= KEEPS * store.report()["tables"].get("obs", {}).get("rows", 0), f"{len(obs)} rows")
    except NoCuratedData:
        pass

    # --- accounting -------------------------------------------------------
    recon = balance_residuals(series, obs)
    build.write("balance_residuals", recon[["product", "region", "period", "implied_change", "stock_change", "residual", "reported_components"]])
    recent = recon[(recon.period >= "2010-01-01") & recon.residual.notna()]
    summary = recent.groupby("product").residual.agg(
        months="size", median_abs=lambda s: float(s.abs().median()), p99_abs=lambda s: float(s.abs().quantile(0.99)),
        within_rounding=lambda s: float((s.abs() <= ROUNDING_KB).mean()))
    build.report["reconciliation"] = json.loads(summary.round(4).reset_index().to_json(orient="records"))
    share = float((recent.residual.abs() <= ROUNDING_KB).mean())
    build.check("monthly balances close within rounding", share >= 0.95, f"{share:.2%} of {len(recent)} region-product-months since 2010")

    net = _wide(obs, series, "net_receipts", BALANCED_PRODUCTS, PADDS, "M").dropna()
    net = net[net.index.get_level_values("period") >= "2010-01-01"]
    worst = float(net.sum(axis=1).abs().quantile(0.99)) if len(net) else np.nan
    build.check("net receipts between regions sum to zero", bool(worst <= ROUNDING_KB), f"99th percentile gap {worst:.0f} kb over {len(net)} product-months")

    for freq, products in (("W", ("GASOLINE", "DISTILLATE", "JET", "RESID")), ("M", ("GASOLINE", "DISTILLATE", "JET", "CRUDE"))):
        s = _wide(obs, series, "stocks_end", products, (*PADDS, "US"), freq).dropna()
        gap = float((s[list(PADDS)].sum(axis=1) - s["US"]).abs().quantile(0.99))
        build.check(f"regional stocks sum to the US total ({freq})", gap <= ROUNDING_KB, f"99th percentile gap {gap:.0f} kb over {len(s)} periods")

    stocks = _wide(obs, series, "stocks_end", BALANCED_PRODUCTS, (*PADDS, "US"), "M")
    change = _wide(obs, series, "stock_change", BALANCED_PRODUCTS, (*PADDS, "US"), "M")
    diff = stocks.groupby(level="product").diff() - change
    diff = diff[diff.index.get_level_values("period") >= "2010-01-01"].stack().abs()
    share = float((diff <= ROUNDING_KB).mean())
    build.check("closing stocks equal opening stocks plus change", share >= 0.93, f"{share:.2%} of {len(diff)} within {ROUNDING_KB:.0f} kb since 2010")

    if (path := reference / "fallback_observations.json").exists():
        reproduced(build, obs, path)
