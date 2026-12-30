"""EIA series that the dataset leaves out: what refineries take in, the quality of their crude, and what it costs.

``calibration`` gives these inputs to the process model, and ``economics`` uses the crude cost. The series come from
EIA's bulk file, which every data refresh downloads. This step reads that file and needs no network:

    cd backend && ../.venv/Scripts/python.exe -X utf8 -m barrel.refining.inputs
"""

from __future__ import annotations

import io
import json
import sys
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import get_settings
from ..connectors import eia_bulk
from ..core.calendar import release_times
from ..store.frames import read_table, table_file
from ..store.raw import atomic_write_bytes, atomic_write_json, utc_now
from .cache import INPUTS_FILE, changed, shared

FOLDER, TABLE, REPORT = INPUTS_FILE.parent.name, INPUTS_FILE.name, "eia_inputs.json"
COMMAND = "cd backend && ../.venv/Scripts/python.exe -X utf8 -m barrel.refining.inputs"
FIRST_MONTH = pd.Timestamp("2010-01-01")

REGIONS = ("US", "P1", "P2", "P3", "P4", "P5", "RD_EC", "RD_AP", "RD_2A", "RD_2B", "RD_2C", "RD_3A", "RD_3B", "RD_3C", "RD_3D", "RD_3E")

#: Item: series code and name. EIA writes the region in two ways, {long} and {short}. Volumes are thousand barrels a day.
ITEMS: dict[str, tuple[str, str]] = {
    "crude": ("PET.M_EPC0_YIY_{long}_2.M", "Crude input"),
    "unfinished_oils": ("PET.M_EPPU_YIY_{long}_2.M", "Net input of unfinished oils"),
    "heavy_gasoils": ("PET.M_EPOUH_YIY_{long}_2.M", "Net input of heavy gasoils"),
    "isobutane": ("PET.M_EPLLBAI_YIY_{long}_MBBLD.M", "Net input of isobutane"),
    "normal_butane": ("PET.M_EPLLBAN_YIY_{long}_MBBLD.M", "Net input of normal butane"),
    "natural_gasoline": ("PET.M_EPLLNG_YIY_{long}_MBBLD.M", "Net input of natural gasoline"),
    "hydrogen": ("PET.M_EPOOOH_YIY_{long}_MBBLD.M", "Input of hydrogen"),
    "FCC": ("PET.MCRCC{short}2.M", "Feed to catalytic crackers"),
    "HCU": ("PET.MCRCH{short}2.M", "Feed to hydrocrackers"),
    "COKER": ("PET.MCRDF{short}2.M", "Feed to cokers"),
    "REFORMER": ("PET.M_NA_YDR_{long}_MBBLD.M", "Feed to reformers"),
    "gravity": ("PET.MCRAP{short}2.M", "Gravity of crude input"),
    "sulfur": ("PET.MCRS1{short}2.M", "Sulfur in crude input"),
}
ODD = {("HCU", "RD_2B"): "PET.MCRCH_R2B_2.M"}
#: Yields that the dataset lacks, because EIA codes this one district in its own way.
YIELDS = {("RD_2C", c): f"PET.M{code}RY_R2C_0.M" for c, code in (
    ("GASOLINE_FIN", "GF"), ("DISTILLATE", "DI"), ("JET", "KJ"), ("KEROSENE", "KE"), ("PETROLEUM_COKE", "CK"), ("ASPHALT_AND_ROAD_OIL", "AP"), ("RESID", "RE"), ("STILL_GAS", "SG"), ("PROCESSING_GAIN", "PG"))}
CRUDE_COST = {"US": "PET.R0000____3.M", **{f"P{n}": f"PET.R00{n}0____3.M" for n in range(1, 6)}}
FUEL_OIL = {"US": "PET.EMA_EPPR_PWG_NUS_DPG.M"}

#: Landed cost of imported crude by gravity band: lowest and highest degrees API, and the series.
BANDS: dict[str, tuple[float, float, str]] = {
    "20_or_less": (0.0, 20.0, "PET.I000000208.M"), "20_to_25": (20.0, 25.0, "PET.I000000258.M"), "25_to_30": (25.0, 30.0, "PET.I000000308.M"),
    "30_to_35": (30.0, 35.0, "PET.I000000358.M"), "35_to_40": (35.0, 40.0, "PET.I000000408.M"), "40_to_45": (40.0, 45.0, "PET.I000000458.M"),
}


def codes() -> dict[str, tuple[str, str]]:
    """Series id: item and region."""
    out = {}
    for item, (code, _) in ITEMS.items():
        for r in REGIONS:
            short = r[3:] if r.startswith("RD_") else r
            long = "NUS" if r == "US" else f"R{r[1]}0" if r[0] == "P" else f"R{short}"
            out[ODD.get((item, r)) or code.format(long=long, short=short)] = (item, r)
    out |= {code: (f"yield.{c}", r) for (r, c), code in YIELDS.items()}
    out |= {code: ("crude_cost", r) for r, code in CRUDE_COST.items()}
    out |= {code: ("fuel_oil_price", r) for r, code in FUEL_OIL.items()}
    out |= {code: (f"landed_cost.{band}", "US") for band, (_, _, code) in BANDS.items()}
    return out


def build(raw_dir: Path, models_dir: Path) -> dict:
    """Read the bulk file and store the series. Returns the report."""
    source = raw_dir / eia_bulk.SOURCE / eia_bulk.FILES["PET"]
    if not source.exists():
        raise FileNotFoundError("EIA's bulk file is not here. Refresh the data first.")
    wanted = codes()
    rows, meta = eia_bulk.read_series(source, set(wanted))
    rows = rows[(rows["period"] >= FIRST_MONTH) & rows["value"].notna()]
    table = pd.DataFrame({
        "item": rows["source_series_id"].map(lambda s: wanted[s][0]).astype("category"), "region": rows["source_series_id"].map(lambda s: wanted[s][1]).astype("category"),
        "period": rows["period"], "value": rows["value"].astype(float),
    }).sort_values(["item", "region", "period"], ignore_index=True)
    report = {
        "built": utc_now(), "source": "EIA bulk file PET.zip", "url": f"{eia_bulk.BASE_URL}/{eia_bulk.FILES['PET']}",
        "first_month": str(table["period"].min().date()), "last_month": str(table["period"].max().date()), "values": len(table),
        "series": {code: {"item": item, "region": region, "name": meta[code].name, "units": meta[code].units, "updated": meta[code].last_updated} for code, (item, region) in wanted.items() if code in meta},
        "not_found": [code for code in wanted if code not in meta],
    }
    folder = models_dir / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    buffer = io.BytesIO()
    table.to_parquet(buffer, index=False)
    atomic_write_bytes(folder / TABLE, buffer.getvalue())
    atomic_write_json(folder / REPORT, report)
    return report


# ---------------------------------------------------------------------------
# Reading them
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Stored:
    values: dict[tuple[str, str], pd.Series]        # item and region: monthly values, in EIA's units
    codes: dict[tuple[str, str], str]               # item and region: EIA's series id
    released: pd.Series                             # month: the moment that EIA published it, in seconds
    report: dict

    def get(self, item: str, region: str, as_of: datetime | None = None) -> pd.Series:
        """One series, with only the months that EIA had published at ``as_of``. Empty if EIA has no such series."""
        s = self.values.get((item, region), _EMPTY)
        return s if as_of is None or s.empty else s[self.released.reindex(s.index).to_numpy() <= as_of.timestamp()]

    def url(self, item: str, region: str) -> str | None:
        code = self.codes.get((item, region))
        return eia_bulk.series_url(code) if code else None


_EMPTY = pd.Series(dtype=float, index=pd.DatetimeIndex([]))


def load(models_dir: Path | None = None) -> Stored | None:
    """The stored series, or None if nobody has built them yet. A new file is read again."""
    folder = (models_dir or get_settings().models_dir) / FOLDER
    return _read(folder, built) if (built := changed(table_file(folder / TABLE))) and (folder / REPORT).exists() else None


@lru_cache(maxsize=2)
def _read(folder: Path, built: int) -> Stored:
    table = read_table(folder / TABLE)
    report = json.loads((folder / REPORT).read_text(encoding="utf-8"))
    item, region = table["item"].astype(str).to_numpy(), table["region"].astype(str).to_numpy()
    period, value = pd.DatetimeIndex(table["period"]), table["value"].to_numpy(dtype=float)
    first = np.flatnonzero(np.r_[True, (item[1:] != item[:-1]) | (region[1:] != region[:-1])]).tolist()        # ``build`` sorts the rows, so each series is one block
    values = {(item[a], region[a]): shared(pd.Series(value[a:b], index=period[a:b])) for a, b in zip(first, [*first[1:], len(table)])}
    months = period.unique().sort_values()
    return Stored(values, {(s["item"], s["region"]): code for code, s in report["series"].items()}, shared(pd.Series(release_times("M", months), index=months)), report)


NOT_BUILT = "EIA's refinery inputs have not been read from the bulk file yet. Run: " + COMMAND


def main() -> int:
    s = get_settings()
    try:
        report = build(s.raw_dir, s.models_dir)
    except FileNotFoundError as exc:
        print(exc)
        return 1
    print(f"Stored {len(report['series'])} EIA series, {report['values']:,} values, {report['first_month']} to {report['last_month']}.")
    if report["not_found"]:
        print(f"EIA has no series for {len(report['not_found'])} of the codes: {', '.join(report['not_found'][:8])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
