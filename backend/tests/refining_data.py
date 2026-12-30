"""A small made-up refinery list for the tests of the refining module. EIA's real list changes every year, these figures do not."""

from __future__ import annotations

import json
import zipfile
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from barrel.analytics.pricing import PRICES
from barrel.config import get_settings

WEEKS = pd.date_range("2024-01-05", "2026-12-18", freq="W-FRI", name="period")

#: Id: name, company, state, PADD, district, crude capacity and its idle part on a calendar day, units on a stream day. Barrels a day.
SITES: dict[str, tuple[str, str, str, str, str, int, int, dict[str, int]]] = {
    "coker-tx": ("Alpha Coker", "Alpha Corp", "TX", "P3", "RD_3B", 300_000, 0, {
        "CDU": 316_000, "VDU": 150_000, "COKER": 60_000, "FCC": 100_000, "HCU": 30_000, "REFORMER": 60_000, "ALKY": 20_000, "HDT_NAPHTHA": 80_000, "HDT_DISTILLATE": 90_000, "HDT_KEROSENE": 30_000}),
    "cracker-la": ("Beta Cracker", "Beta Inc", "LA", "P3", "RD_3C", 100_000, 0, {"CDU": 106_000, "VDU": 40_000, "FCC": 40_000, "REFORMER": 20_000, "ALKY": 8_000, "HDT_NAPHTHA": 25_000, "HDT_DISTILLATE": 30_000}),
    "skimmer-tx": ("Beta Skimmer", "Beta Inc", "TX", "P3", "RD_3B", 50_000, 0, {"CDU": 53_000, "REFORMER": 9_000, "HDT_NAPHTHA": 10_000}),
    "idle-la": ("Gamma Splitter", "Gamma LLC", "LA", "P3", "RD_3C", 40_000, 40_000, {"CDU": 42_000}),
    "parts-tx": ("Delta Parts", "Delta LP", "TX", "P3", "RD_3B", 0, 0, {"ALKY": 12_000}),
}


def tables(sites: dict = SITES, day: str = "2026-01-01", out: str = "2026-06-26") -> dict[str, pd.DataFrame]:
    """The two refinery tables in the form of the real dataset. EIA leaves out the units that a site does not have."""
    listed, units = [], []
    for i, (name, company, state, padd, district, crude, idle, has) in sites.items():
        listed.append(dict(
            refinery_id=i, name=name, operator=f"{company.split()[0]} Refining", parent=company, site=name.split()[0], state=state, padd=padd, district=district, lat=29.7, lon=-95.0, location_basis="atlas",
            operating_classification="idle" if crude and idle == crude else "operating", cdu_operable_bcd=float(crude), cdu_operating_bcd=float(crude - idle), cdu_idle_bcd=float(idle), cdu_bsd=float(has.get("CDU", 0)),
            capacity_date=pd.Timestamp(day), released=pd.Timestamp(out), complexity_index=5.0 if crude else np.nan, complexity_unscored=""))
        units += [dict(refinery_id=i, unit_id=u, source_label=f"{u}, DISTILLATE" if u == "HCU" else u, value=float(x), unit="b/sd", year_basis="current") for u, x in has.items()]
        units.append(dict(refinery_id=i, unit_id="FCC", source_label="FCC", value=999_999.0, unit="b/cd", year_basis="next"))         # another basis and year, which nobody may add
    return {"refineries": pd.DataFrame(listed), "refinery_units": pd.DataFrame(units)}


def small_repo(make_repo, utilization: float | None = 90.0, sites: dict = SITES, **more):
    """A dataset with the list above and a weekly utilization on the Gulf Coast."""
    weekly = pd.Series(80.0 if utilization is None else float(utilization), index=WEEKS)
    repo = make_repo({("W", "utilization", "CRUDE", "P9" if utilization is None else "P3"): weekly})
    repo.store.tables |= {**tables(sites), **more}
    return repo


def bulk_file(folder: Path, series: dict[str, dict[str, float | None]]) -> Path:
    """EIA's bulk file with a few monthly series, newest month first as in the real one. Returns the folder of raw data."""
    path = folder / "raw" / "eia_bulk" / "PET.zip"
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps({"series_id": code, "name": f"Name of {code}", "units": "Thousand Barrels per Day", "f": "M", "start": min(months), "end": max(months), "last_updated": "2026-12-01T00:00:00-05:00",
                         "data": [[m, x] for m, x in sorted(months.items(), reverse=True)]}, separators=(",", ":")) for code, months in series.items()]
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("PET.txt", "\n".join(lines))
    return folder / "raw"


def stored_inputs_in(monkeypatch, data_dir: Path) -> Path:
    """Let the module look for its stored EIA inputs in another data folder. Returns the folder of models in it."""
    other = replace(get_settings(), data_dir=data_dir)
    for module in ("cache", "inputs"):
        monkeypatch.setattr(f"barrel.refining.{module}.get_settings", lambda: other)
    return other.models_dir


#: A flat market, in the units in which EIA publishes each price: $/bbl for crude, $/gal for products.
FLAT = {"WTI": 70.0, "BRENT": 75.0, "GASOLINE_NYH": 2.1, "GASOLINE_USGC": 2.0, "ULSD_NYH": 2.6, "ULSD_USGC": 2.5, "HEATING_OIL_NYH": 2.4, "JET_USGC": 2.4, "GASOLINE_LA": 2.5, "DIESEL_LA": 2.7, "PROPANE_MB": 0.8}
DAYS = pd.date_range("2024-01-02", "2026-12-22", freq="B", name="period")


def market_repo(make_repo, utilization: float = 90.0, sites: dict = SITES, **prices):
    """The small list of refineries in a market where no price moves. ``prices`` replaces some of them."""
    data = {("W", "utilization", "CRUDE", "P3"): pd.Series(utilization, index=WEEKS)}
    for i, x in {**FLAT, **prices}.items():
        freq, component, product, place = PRICES[i].key.split(".", 3)
        data[freq, component, product, place] = pd.Series(float(x), index=DAYS)
    repo = make_repo(data)
    repo.store.tables |= tables(sites)
    return repo
