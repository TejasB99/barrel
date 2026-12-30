"""The small reference set: a few real EIA figures for a computer that cannot download anything.

    python -m barrel.ingest.build --fallback

They were collected before BARREL's first download: weekly stocks by region for six weeks, and one month of the
distillate balance on the East Coast and the Gulf Coast. They are not current. BARREL never extends them, adds
no US total to them and trains nothing on them. The top bar and the balance screen say what they are.
"""

from __future__ import annotations

import json

import pandas as pd

from ..config import Settings
from ..connectors.eia_bulk import SeriesMeta
from ..store.curated import CuratedStore
from ..store.raw import utc_now
from . import checks
from .build import build_lock
from .normalize import build_tables, load_map

FILE = "fallback_observations.json"


def build_reference_set(settings: Settings) -> str:
    """Publish the reference set. Returns its version. It never replaces a downloaded dataset."""
    store = CuratedStore(settings)
    with build_lock(settings):
        if store.pointer.exists() and not store.report().get("reference_set"):
            raise ValueError("Downloaded data is in use, and the small reference set would hide it. Nothing was changed.")
        store.clear_leftovers()
        figures = pd.DataFrame(json.loads((settings.reference_dir / FILE).read_text(encoding="utf-8"))["observations"])
        rows = {r.key: r for r in load_map(settings.reference_dir / "eia_series_map.csv") if r.key in set(figures.key)}
        obs = pd.DataFrame({"source_series_id": figures.key.map(lambda k: rows[k].series_id), "period": pd.to_datetime(figures.period),
                            "value": figures.value.astype(float), "flag": ""})
        meta = {r.series_id: SeriesMeta(r.series_id, r.name, r.units, r.freq, "", "", 0, "") for r in rows.values()}
        with store.build() as build:
            series, table, drift = build_tables(list(rows.values()), obs, meta)
            gaps = checks.balance_residuals(series, table)
            build.check("reference figures complete", not drift and len(table) == len(figures), f"{len(table)} of {len(figures)} figures in {len(series)} series")
            build.check("monthly balances close within rounding", bool((gaps.residual.abs() <= checks.ROUNDING_KB).all()), f"largest gap {gaps.residual.abs().max():.0f} kb over {len(gaps)} region-months")
            for name, content in {"series": series, "obs": table, "trade_series": series.iloc[:0], "trade_obs": table.iloc[:0],
                                  "balance_residuals": gaps[["product", "region", "period", "implied_change", "stock_change", "residual", "reported_components"]]}.items():
                build.write(name, content)
            first, last = table.period.min(), table.period.max()
            build.report["reference_set"] = f"{first:%B} to {last:%B %Y}"
            build.report["latest_week"] = f"{last:%Y-%m-%d}"
            build.report["stages"] = {"reference": {"ok": True, "refreshed_at": utc_now(), "seconds": 0.0}}
            build.report["notes"].append(f"These are reference figures for {first:%B} to {last:%B %Y}, not current data. Run refresh.ps1 to download the full dataset.")
    return store.current_version()
