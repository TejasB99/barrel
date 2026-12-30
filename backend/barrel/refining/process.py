"""A refinery as a chain of process units: what goes in, where each stream goes, and what comes out.

This is a yield model, not a simulator. It keeps a volume balance. Every barrel that enters a unit
leaves it as a product, as feed for another unit, as refinery fuel, or as processing gain.

    plant = Plant.from_refinery(repo, "baytown-tx")     # or Plant.from_region(repo, "P3")
    result = run(plant, Settings(utilization=0.92, availability={"FCC": 0.0}))

How a run works:

1. A ``Plant`` holds the unit capacities that EIA reports. BARREL has no source for the crude, the unit
   loads and the purchases of one site. The averages of its region stand in for them, with two rules
   for a single site: its crude is heavier if it has a big coker or asphalt plant (``fitted_crude``), and it
   buys the gasoil that its crackers lack. With these rules, all sites added together come much closer to
   EIA's regional yields than with the plain average (see ``calibration``).
2. ``parameters`` lists every number that the model uses, with its range and source. A user can change
   any of them through ``Settings.overrides``.
3. ``_Pass`` sends each stream along ``blending.routing_order`` of the process file and writes down each
   movement, in barrels per 100 barrels of normal crude.
4. ``run`` turns the result into thousand barrels a day.

An outage follows ``outages.steps``. The model first runs the plant without the outage. Then it takes the
lost capacity away, cuts crude because the feed of the lost unit has no home, and lets the other units take
part of the load. ``explain`` splits the change into the lost unit and the crude that is not run.

Two crude capacities matter. EIA measures utilization against the calendar-day capacity. Units are sized
in stream days, which is what they can do on a good day. ``Settings.utilization`` uses the first.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field, replace
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Mapping

import numpy as np
import pandas as pd

from ..config import get_settings
from ..store.repo import Repo
from .cache import PROCESS_FILE, changed, remembered

#: Units in the order that oil meets them.
UNITS: dict[str, str] = {
    "CDU": "Crude unit", "VDU": "Vacuum unit", "COKER": "Coker", "HDT_GASOIL": "Gasoil hydrotreater", "FCC": "Catalytic cracker", "HCU": "Hydrocracker",
    "HDT_NAPHTHA": "Naphtha hydrotreater", "REFORMER": "Reformer", "ISOM": "Isomerization unit", "ALKY": "Alkylation unit", "HDT_KERO": "Kerosene hydrotreater",
    "HDT_DIESEL": "Diesel hydrotreater",
}
EIA_UNIT = {**{u: u for u in UNITS}, "HDT_KERO": "HDT_KEROSENE", "HDT_DIESEL": "HDT_DISTILLATE"}      # unit ids in the refinery tables
PRODUCT_BASIS = frozenset({"ALKY", "ISOM"})     # EIA counts what these two make, not what they take in
CONVERSION = ("FCC", "HCU", "COKER", "REFORMER")

PRODUCTS: dict[str, str] = {
    "GASOLINE": "Gasoline", "JET": "Jet fuel", "DISTILLATE": "Diesel and heating oil", "RESID": "Residual fuel oil", "LPG": "Propane, propylene and butanes",
    "PETCHEM_NAPHTHA": "Naphtha for sale", "ASPHALT": "Asphalt", "COKE": "Petroleum coke", "OTHER": "Sulfur and other products", "GASOIL_SALES": "Unfinished gasoil for sale",
}
FEEDS: dict[str, str] = {
    "heavy_gasoils": "Gasoil", "isobutane": "Isobutane", "normal_butane": "Normal butane", "natural_gasoline": "Natural gasoline", "hydrogen": "Hydrogen", "residue": "Residue", "naphtha": "Naphtha",
}
CUTS: dict[str, str] = {
    "lpg": "Propane and butane", "light_naphtha": "Light naphtha", "heavy_naphtha": "Heavy naphtha", "kerosene": "Kerosene", "diesel": "Diesel", "atmospheric_gasoil": "Atmospheric gasoil",
    "vacuum_gasoil": "Vacuum gasoil", "vacuum_residue": "Vacuum residue",
}

#: Every place on the flow diagram: name, kind, column from the left and row from the top.
NODES: dict[str, tuple[str, str, int, int]] = {
    "CRUDE": ("Crude oil", "feed", 0, 5), "MARKET": ("Bought feeds", "feed", 0, 1),
    "CDU": (UNITS["CDU"], "unit", 1, 5), "VDU": (UNITS["VDU"], "unit", 2, 8), "COKER": (UNITS["COKER"], "unit", 3, 9),
    "HDT_GASOIL": (UNITS["HDT_GASOIL"], "unit", 4, 7), "FCC": (UNITS["FCC"], "unit", 5, 6), "HCU": (UNITS["HCU"], "unit", 4, 5),
    "HDT_NAPHTHA": (UNITS["HDT_NAPHTHA"], "unit", 5, 2), "REFORMER": (UNITS["REFORMER"], "unit", 6, 2), "ISOM": (UNITS["ISOM"], "unit", 6, 1), "ALKY": (UNITS["ALKY"], "unit", 6, 5),
    "HDT_KERO": (UNITS["HDT_KERO"], "unit", 5, 3), "HDT_DIESEL": (UNITS["HDT_DIESEL"], "unit", 5, 4),
    "GAS": ("Gas plant", "junction", 6, 0), "HYDROGEN": ("Hydrogen system", "junction", 6, 3),
    "LPG": (PRODUCTS["LPG"], "product", 7, 0), "GASOLINE": (PRODUCTS["GASOLINE"], "product", 7, 1), "PETCHEM_NAPHTHA": (PRODUCTS["PETCHEM_NAPHTHA"], "product", 7, 2),
    "JET": (PRODUCTS["JET"], "product", 7, 3), "DISTILLATE": (PRODUCTS["DISTILLATE"], "product", 7, 4), "GASOIL_SALES": (PRODUCTS["GASOIL_SALES"], "product", 7, 5),
    "RESID": (PRODUCTS["RESID"], "product", 7, 6), "ASPHALT": (PRODUCTS["ASPHALT"], "product", 7, 7), "COKE": (PRODUCTS["COKE"], "product", 7, 8), "OTHER": (PRODUCTS["OTHER"], "product", 7, 9),
    "FUEL": ("Refinery fuel", "fuel", 7, 10),
}

#: Every material that moves: name and colour group.
MATERIALS: dict[str, tuple[str, str]] = {
    "crude": ("Crude oil", "crude"),
    "light_ends": ("Propane and butanes", "light_ends"), "isobutane": ("Isobutane", "light_ends"), "normal_butane": ("Butane", "light_ends"), "olefins": ("Propylene and butylenes", "light_ends"),
    "light_naphtha": ("Light naphtha", "naphtha"), "heavy_naphtha": ("Heavy naphtha", "naphtha"), "treated_naphtha": ("Treated naphtha", "naphtha"),
    "fcc_gasoline": ("Cracked gasoline", "gasoline"), "reformate": ("Reformate", "gasoline"), "alkylate": ("Alkylate", "gasoline"), "isomerate": ("Isomerate", "gasoline"),
    "hydrocracked_light_naphtha": ("Hydrocracked light naphtha", "gasoline"), "natural_gasoline": ("Natural gasoline", "gasoline"),
    "kerosene": ("Kerosene", "jet"), "distillate": ("Diesel-range oil", "distillate"), "light_cycle_oil": ("Light cycle oil", "distillate"),
    "gasoil": ("Gasoil", "gasoil"), "treated_gasoil": ("Treated gasoil", "gasoil"), "slurry_oil": ("Slurry oil", "residue"),
    "residue": ("Residue", "residue"), "petroleum_coke": ("Petroleum coke", "coke"), "catalyst_coke": ("Coke burnt off the catalyst", "fuel"), "fuel_gas": ("Fuel gas", "fuel"),
    "hydrogen": ("Hydrogen", "hydrogen"), "hydrogen_sulfide": ("Sulfur compounds", "other"),
}

LIMITATIONS: tuple[str, ...] = (
    "This is a yield model, not a simulator. It uses average yields for each unit and does not solve temperatures, pressures or catalysts.",
    "EIA reports the capacity of each unit, not its daily feed. For one refinery, BARREL estimates the crude from its units, and takes the unit loads and the share of jet from its region.",
    "The model makes one average gasoline. It does not make separate grades, and octane and vapor pressure mix in a straight line.",
    "Gas counts in fuel oil equivalent barrels and coke counts at five barrels a short ton, as EIA does.",
    "The model is too low on fuel gas and too high on naphtha for sale: 3.5 and 4.7 barrels per 100 of crude, where EIA reports 5.1 and 2.4 for the US in 2025.",
)


# ---------------------------------------------------------------------------
# The process file
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Library:
    """``refining_process.json``, indexed by id."""

    stamp: int | None               # time of the last change to the file
    raw: dict
    crudes: dict[str, dict]
    units: dict[str, dict]
    types: dict[str, dict]
    regions: dict[str, dict]
    sources: dict[str, dict]

    @property
    def settings(self) -> dict[str, dict]:
        return self.raw["blending"]["settings"]

    def mode(self, unit: str, mode: str) -> dict:
        return next(m for m in self.units[unit]["modes"] if m["id"] == mode)


def library(folder: Path | None = None) -> Library:
    """The process file. A changed file is read again. One run asks for it many times, so it looks at the disk once a second at most."""
    return _current(folder or get_settings().reference_dir, int(time.monotonic()))


@lru_cache(maxsize=4)
def _current(folder: Path, second: int) -> Library:
    path = folder / PROCESS_FILE
    return _read(path, changed(path))


def _for_readers(value, sources: dict[str, dict]):
    """The notes of the file name a source by its id. On screen it has the name of its publisher."""
    if isinstance(value, dict):
        return {k: _for_readers(v, sources) for k, v in value.items()}
    if isinstance(value, list):
        return [_for_readers(v, sources) for v in value]
    if not isinstance(value, str) or not re.search(r"\bsources? [a-z]+_", value):
        return value
    value = re.sub(r"\bsources? (?=[a-z]+_)", "", re.sub(r" of source (?=[a-z]+_)", ", ", value))
    return re.sub(r"\b[a-z]+(?:_[a-z0-9]+)+\b", lambda m: sources[m[0]]["publisher"] if m[0] in sources else m[0], value)


@lru_cache(maxsize=2)
def _read(path: Path, stamp: int | None) -> Library:
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw = _for_readers(raw, raw["sources"])
    index = lambda rows: {row["id"]: row for row in rows}
    return Library(stamp, raw, index(raw["crudes"]), index(raw["units"]), index(raw["archetypes"]), raw["blending"]["regional_settings"], raw["sources"])


# ---------------------------------------------------------------------------
# Plants
# ---------------------------------------------------------------------------
TYPE_NAMES = {"topping": "Topping plant", "simple": "Simple plant (hydroskimming)", "conversion": "Cracking plant", "complex": "Coking plant", "us_average": "US average plant"}


@dataclass(frozen=True)
class Plant:
    """One refinery, all refineries of a region added together, or the average plant of one type."""

    id: str
    name: str
    kind: str                               # refinery | region | type
    region: str                             # whose averages fill the gaps: US, a PADD or a refining district
    capacity: Mapping[str, float]           # by unit, kb/d on a stream day. ALKY and ISOM count product, all others count feed
    calendar_kbd: float                     # operable crude capacity on a calendar day, the basis of EIA's utilization
    asphalt_kbd: float = 0.0                # asphalt capacity on a stream day
    hydrocracker_distillate_pct: float = 0.0    # share of the hydrocracker that is built for diesel-range feed
    sites: int = 1
    padd: str | None = None
    capacity_date: date | None = None       # the day that EIA's capacities describe
    released: date | None = None            # the day that EIA published them
    closed: tuple[str, ...] = ()            # sites taken out, because they closed after EIA's list
    crude_mix: tuple[tuple[str, float], ...] = ()   # one site: crude ids and shares that fit its units. Empty: the average crude of the region
    crude_note: str | None = None           # one site: why it runs another crude than the rule gives
    left_out: tuple[tuple[str, float], ...] = ()    # units that treat residue but are not in the model, with their capacity
    idle_kbd: float = 0.0                   # crude capacity that EIA listed as idle on the capacity date, on a calendar day
    calendar_from: tuple[pd.Timestamp, str] | None = None       # a region: the date and the series of ``calendar_kbd``. None: the sum of EIA's yearly list

    @classmethod
    def from_refinery(cls, repo: Repo, refinery_id: str) -> "Plant":
        """One refinery with the capacities that EIA reports for it."""
        plants = sites(repo)
        if refinery_id not in plants:
            listed = capacities(repo)["name"]
            if refinery_id in listed:
                raise LookupError(f"EIA reports no crude capacity for {listed[refinery_id]}, so the process model cannot run it.")
            raise LookupError("BARREL has no refinery with this id. Choose one from the refinery list.")
        return plants[refinery_id]

    @classmethod
    def from_region(cls, repo: Repo, region: str, as_listed: bool = False) -> "Plant":
        """All refineries of the US, a PADD (``P3``) or a refining district (``RD_3B``), added together.

        The units come from EIA's yearly list, without the sites that closed since. The crude capacity is EIA's own figure
        for the region in the week of this view, so that the crude run agrees with the weekly report. ``as_listed`` gives
        the list as it was."""
        if region not in library().regions:
            raise LookupError(f"The process model has no averages for the region {region}. Choose the US, a PADD or one of EIA's refining districts.")
        plant = _regional(repo, region, as_listed)
        if plant is None:
            raise LookupError(f"This dataset has no refinery with crude capacity {in_place(region)}.")
        return plant

    @classmethod
    def _from_rows(cls, region: str, rows: pd.DataFrame, as_listed: bool) -> "Plant | None":
        rows = rows if region == "US" else rows[rows["padd" if region[0] == "P" else "district"] == region]
        rows = rows[rows["calendar"] > 0]
        shut = rows[rows["closed"] & (not as_listed)]
        rows = rows.drop(index=shut.index)
        if not len(rows):
            return None
        total = {**rows.iloc[0].to_dict(), **rows.sum(numeric_only=True).to_dict(), "padd": rows["padd"].iloc[0] if rows["padd"].nunique() == 1 else None}
        return cls._from_row(region, REGION_NAMES.get(region, region), "region", region, total, sites=len(rows), closed=tuple(shut["name"]))

    @classmethod
    def _from_row(cls, plant_id: str, name: str, kind: str, region: str, row: Mapping, **more) -> "Plant":
        cracked = row["HCU_distillate"] + row["HCU_other"]
        return cls(plant_id, name, kind, region, {u: float(row[u]) for u in UNITS}, float(row["calendar"]), float(row["ASPHALT"]), float(100 * row["HCU_distillate"] / cracked) if cracked > 0 else 0.0,
                   padd=row["padd"], capacity_date=row["capacity_date"].date(), released=row["released"].date(), idle_kbd=float(row["idle"]), **more)

    @classmethod
    def of_type(cls, type_id: str, size_kbd: float = 100.0, region: str = "US") -> "Plant":
        """The average US plant of one type, from the capacities of all such plants. ``size_kbd`` is its crude capacity on a calendar day."""
        lib = library()
        if type_id not in lib.types:
            raise LookupError(f"Unknown plant type: {type_id}. Choose from {', '.join(lib.types)}.")
        t = lib.types[type_id]
        stream = size_kbd / t["calendar_to_stream_day"]["mid"]
        return cls(type_id, TYPE_NAMES.get(type_id, t["name"]), "type", region, {u: stream * v["mid"] / 100 for u, v in t["unit_ratios"].items()}, size_kbd, stream * t["other_capacity"]["asphalt"]["mid"] / 100,
                   t.get("hydrocracker_feed_split_pct", {}).get("distillate", 0.0), t["refineries"])

    @property
    def stream_kbd(self) -> float:
        return self.capacity["CDU"]


#: Units that EIA lists and the model leaves out, although they take residue. The process file gives no yields for them.
LEFT_OUT = {"SDA": "solvent deasphalting unit", "HDT_RESID": "residue hydrotreater"}
LIGHT_CRUDE, HEAVY_CRUDE = "light_sweet", "heavy_canadian"
#: States where the rule for a site's crude fails: the crude that BARREL takes instead (None: the average crude of the region), and why.
STATE_CRUDE: dict[str, tuple[str | None, str]] = {
    "AK": ("alaska_north_slope", "BARREL's assumption: refineries in Alaska run Alaska crude, because the state produces its own and has no crude pipeline from outside."),
    "HI": (None, "BARREL's assumption: the refinery in Hawaii runs the average crude of the West Coast. Its units would fit a light crude, but its owner reports that almost a third of its output is fuel oil."),
}

REGION_NAMES = {
    "US": "United States", "P1": "East Coast (PADD 1)", "P2": "Midwest (PADD 2)", "P3": "Gulf Coast (PADD 3)", "P4": "Rocky Mountain (PADD 4)", "P5": "West Coast (PADD 5)",
    "RD_EC": "East Coast district", "RD_AP": "Appalachian No. 1 district", "RD_2A": "Indiana, Illinois and Kentucky district", "RD_2B": "Minnesota, Wisconsin and Dakotas district", "RD_2C": "Oklahoma, Kansas and Missouri district",
    "RD_3A": "Texas Inland district", "RD_3B": "Texas Gulf Coast district", "RD_3C": "Louisiana Gulf Coast district", "RD_3D": "North Louisiana and Arkansas district", "RD_3E": "New Mexico district",
}


@remembered(8)
def capacities(repo: Repo) -> pd.DataFrame:
    """One row for each site: capacity by unit in kb/d on a stream day, crude capacity on a calendar day, and whether it has closed since.

    EIA's list describes 1 January. A site that closed later stays in the list, so ``closed`` marks it.
    """
    try:
        listed, units = repo.table("refineries"), repo.table("refinery_units")
    except (KeyError, OSError, FileNotFoundError) as exc:
        raise LookupError("This dataset has no refinery list. Refresh the data first.") from exc
    listed = listed.set_index("refinery_id")
    now = units[(units["year_basis"] == "current") & (units["unit"] == "b/sd")]
    wide = now.pivot_table(index="refinery_id", columns="unit_id", values="value", aggfunc="sum").reindex(listed.index).fillna(0.0) / 1000      # EIA lists only the units that a site has
    out = pd.DataFrame({u: wide[k] if (k := EIA_UNIT[u]) in wide else 0.0 for u in UNITS}, index=listed.index)
    for u in ("ASPHALT", *LEFT_OUT):
        out[u] = wide[u] if u in wide else 0.0
    cracker = now[now["unit_id"] == "HCU"]
    diesel = cracker["source_label"].str.contains("DISTILLATE")
    for name, part in (("HCU_distillate", cracker[diesel]), ("HCU_other", cracker[~diesel])):
        out[name] = (part.groupby("refinery_id")["value"].sum() / 1000).reindex(listed.index).fillna(0.0)
    out["calendar"] = listed["cdu_operable_bcd"].fillna(0.0) / 1000
    out["idle"] = listed["cdu_idle_bcd"].fillna(0.0) / 1000
    for column in ("name", "state", "padd", "district"):
        out[column] = listed[column].astype(str)
    for column in ("capacity_date", "released"):
        out[column] = pd.to_datetime(listed[column])
    out["closed"] = out.index.isin(list(closures(repo)))
    return out


@remembered(256)
def _regional(repo: Repo, region: str, as_listed: bool) -> Plant | None:
    plant = Plant._from_rows(region, capacities(repo), as_listed)
    if plant is None or as_listed or (now := operable_capacity(repo, region)) is None:
        return plant
    return replace(plant, calendar_kbd=now[1], calendar_from=(now[0], now[2]))


def operable_capacity(repo: Repo, region: str) -> tuple[pd.Timestamp, float, str] | None:
    """EIA's crude capacity of a region, with its date and its series. It follows new units and closures during the year. The yearly list cannot."""
    for key in (f"{freq}.capacity_operable.CRUDE.{region}" for freq in "WM"):
        if (last := repo.latest(key)) is not None and last[1] > 0:
            return last[0], last[1], key
    return None


@remembered(4)  # 0.2 MB each: the present and a few past dates
def sites(repo: Repo) -> dict[str, Plant]:
    """Every site with crude capacity, ready to run."""
    rows = capacities(repo)
    crude, out = fitted_crude(rows), {}
    for i, row in rows.to_dict("index").items():
        if row["calendar"] > 0:
            note = STATE_CRUDE[row["state"]][1] if row["state"] in STATE_CRUDE else None
            out[i] = Plant._from_row(i, row["name"], "refinery", row["district"], row, crude_mix=crude[i], crude_note=note, left_out=tuple((LEFT_OUT[u], float(row[u])) for u in LEFT_OUT if row[u] > 0))
    return out


def fitted_crude(rows: pd.DataFrame) -> dict[str, tuple[tuple[str, float], ...]]:
    """A crude that fits each site: the average crude of its region, moved towards light or heavy crude.

    A region's average crude cannot suit every site in it. A site with a big coker buys heavier crude than a site
    without one. The rule: crude holds the vacuum residue that the coker and the asphalt plant use at the region's
    average load, plus or minus the same number of points at every site. That number is chosen so that all sites of
    the region together get the residue of its average crude. ``STATE_CRUDE`` names the sites that do not follow the rule,
    and the others balance around them. This is an estimate. BARREL has no source for the crude that a site runs.
    """
    lib, out = library(), {}
    residue = lambda c: lib.crudes[c]["yields"]["vacuum_residue"]["mid"]
    least, most = residue(LIGHT_CRUDE), residue(HEAVY_CRUDE)
    for region, peers in rows[rows["calendar"] > 0].groupby("district"):
        own = lib.regions[region]
        load = lambda u: ((_regional_load(lib, region, u) if u != "CDU" else own["crude_load"]) or lib.units[u]["typical_load"])["mid"]
        used = peers["COKER"] * load("COKER") + peers["ASPHALT"] * (own.get("asphalt_load") or lib.settings["asphalt_load"])["mid"]
        need, weight = (100 * used / (peers["CDU"] * load("CDU"))).to_numpy(), (peers["CDU"] / peers["CDU"].sum()).to_numpy()
        usual = own["crude_id"]
        given = [STATE_CRUDE[s][0] or usual if s in STATE_CRUDE else None for s in peers["state"]]
        held = np.array([residue(c) if c else np.nan for c in given])
        average, low, high = residue(usual), -100.0, 100.0
        for _ in range(50):                 # more points always mean more residue, so halving the range finds the number
            middle = (low + high) / 2
            low, high = (middle, high) if np.where(np.isnan(held), (need + middle).clip(least, most), held) @ weight < average else (low, middle)
        for i, target, own_crude in zip(peers.index, need + low, given):
            if own_crude:
                out[i] = ((own_crude, 1.0),)
                continue
            other = LIGHT_CRUDE if target < average else HEAVY_CRUDE
            gap = residue(other) - average
            share = min(1.0, max(0.0, (target - average) / gap)) if abs(gap) > 1e-9 else 0.0
            out[i] = tuple((c, round(x, 4)) for c, x in ((usual, 1 - share), (other, share)) if x > 5e-5)
    return out


def closures(repo: Repo) -> dict[str, dict]:
    """Sites that closed after EIA's list and before the date of this view, from the process file. A site still counts in the month in which it closed."""
    listed = repo.table("refineries")
    today = pd.Timestamp(repo.as_of).tz_localize(None) if repo.as_of is not None else pd.Timestamp.now()
    out = {}
    for change in library().raw["blending"]["capacity_changes_in_2026"]:
        if today < pd.Timestamp(change["date"]) + pd.offsets.MonthBegin(1):
            continue
        size = change["capacity"]["values"]["CDU"]
        named = listed["site"].map(lambda s: str(s) in change["site"])
        out |= {i: change for i in listed.loc[named & (listed["padd"] == change["region"]) & (listed["cdu_bsd"] == size), "refinery_id"]}
    return out


def utilization(repo: Repo, region: str) -> tuple[pd.Timestamp, float, str]:
    """The latest weekly utilization of the US or a PADD in percent, with its week and its series. EIA has no weekly figure for a district, so a district gets its PADD's."""
    padd = "P1" if region in ("RD_EC", "RD_AP") else f"P{region[3]}" if region.startswith("RD_") else region
    key = f"W.utilization.CRUDE.{padd}"
    last = repo.latest(key)
    if last is None:
        raise LookupError("This dataset has no weekly utilization for this region yet. Choose a later date.")
    return last[0], last[1], key


def usual_utilization(repo: Repo, plant: Plant) -> float | None:
    """The share of capacity that a run starts from. None, the average of 2025, if the view has no weekly figure yet."""
    try:
        return min(1.2, utilization(repo, plant.padd or plant.region)[1] / 100)
    except LookupError:
        return None


# ---------------------------------------------------------------------------
# Every number the model uses
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Parameter:
    """One number of the model. A user can change it by its id."""

    id: str
    group: str                      # operation | crude | yields | blending | purchases | outage
    name: str
    value: float
    low: float | None
    high: float | None
    unit: str
    basis: str                      # published | assumption
    source: str | None              # id in the process file
    note: str | None
    process: str | None = None      # the unit that it belongs to


#: Yield sets. Two hydrotreaters have one set for easy feed and one for cracked feed.
RECIPES: dict[str, tuple[str, str, str]] = {
    "FCC": ("FCC", "gasoline", ""), "HCU": ("HCU", "distillate", ""), "COKER": ("COKER", "medium_sour_residue", ""), "REFORMER": ("REFORMER", "ron_100", ""), "ISOM": ("ISOM", "once_through", ""),
    "HDT_GASOIL": ("HDT_GASOIL", "fcc_feed", ""), "HDT_KERO": ("HDT_KERO", "straight_run", ""), "HDT_DIESEL": ("HDT_DIESEL", "straight_run", ""), "HDT_DIESEL_CRACKED": ("HDT_DIESEL", "cracked", " from cracked feed"),
    "HDT_NAPHTHA": ("HDT_NAPHTHA", "straight_run", ""), "HDT_NAPHTHA_COKER": ("HDT_NAPHTHA", "coker_naphtha", " from coker naphtha"),
}
#: Blending settings of the file: id here, id in the file, name.
_BLENDING = (
    ("naphtha_to_jet", "naphtha_325_375F_to_jet", "Heavy end of naphtha that goes to jet and diesel"), ("diesel_to_jet", "distillate_500_550F_to_jet_max", "Light end of diesel that may go to jet"),
    ("gasoil_to_diesel", "gasoil_650_700F_to_diesel", "Light gasoil that goes to diesel"), ("fcc_residue", "fcc_residue_feed_max", "Most residue in catalytic cracker feed"),
    ("slurry_to_other", "slurry_oil_to_other", "Slurry oil sold for other uses than fuel oil"), ("butane_to_isobutane", "butane_to_isobutane_max", "Own butane that can become isobutane"),
)
_COMPONENTS = {
    "fcc_gasoline": "Cracked gasoline", "reformate": "Reformate", "alkylate": "Alkylate from butylenes", "alkylate_propylene": "Alkylate from propylene", "isomerate": "Isomerate",
    "hydrocracked_light_naphtha": "Hydrocracked light naphtha", "natural_gasoline": "Natural gasoline", "normal_butane": "Butane", "light_naphtha": "Light naphtha", "heavy_naphtha": "Heavy naphtha",
}
NOT_KNOWN = "BARREL has no source for this at one refinery. The model uses zero until you set it."
NO_CRUDE_SOURCE = "BARREL has no source for the crude that it runs."


#: Settings that change the usual value of other settings.
_LEADING = ("hydrocracker_naphtha_share", "fcc_diesel_share", "reformate_octane", "residue_carbon", "octane_min")


def parameters(plant: Plant, crude: str | None = None, changed: Mapping[str, float] | None = None) -> dict[str, Parameter]:
    """Every number that a run of this plant uses, by id, before the user's own values.

    A few settings change others. For example, the share of naphtha in the hydrocracker decides its yields.
    Pass the user's values in ``changed`` to see the numbers that go with them.
    """
    return _table(plant, crude, changed or {}).known


#: Settings that move oil between gasoline and diesel: the value that makes the most gasoline and the value that makes the most diesel.
#: A string names the setting that holds the value. None leaves the setting alone.
SHIFT: dict[str, tuple[float | str | None, float | str | None]] = {
    "naphtha_to_jet": (0.0, 100.0), "gasoil_to_diesel": (0.0, 100.0), "hydrocracker_naphtha_share": (100.0, 0.0), "fcc_diesel_share": (0.0, 100.0),
    "load.REFORMER": ("most.REFORMER", None), "load.ISOM": ("most.ISOM", None),
}


def shifted(plant: Plant, shift: float, crude: str | None = None) -> dict[str, float]:
    """Settings that trade gasoline for diesel. ``shift`` runs from -1, the most gasoline, over 0, the usual values, to 1, the most diesel."""
    if not -1 <= shift <= 1:
        raise ValueError("The shift between gasoline and diesel must be between -100% and 100%.")
    usual, out = parameters(plant, crude), {}
    for k, ends in SHIFT.items():
        end = ends[shift > 0]
        end = usual[end].value if isinstance(end, str) else end
        if shift and end is not None and end != usual[k].value:
            out[k] = usual[k].value + abs(shift) * (end - usual[k].value)
    return out


@dataclass(frozen=True)
class _Table:
    """The parameters of a plant, ready to run."""

    known: dict[str, Parameter]
    value: dict[str, float]
    groups: dict[str, tuple[str, ...]]      # parts that share a total, by prefix


def _table(plant: Plant, crude: str | None, changed: Mapping[str, float]) -> _Table:
    lib = library()
    leading = tuple((k, float(changed[k])) for k in _LEADING if k in changed)
    no_vacuum = plant.capacity["FCC"] > 0 and not plant.capacity["VDU"] > 0
    return _tabulate(lib.stamp, plant.kind, plant.id if plant.kind == "type" else "", plant.region, plant.hydrocracker_distillate_pct, plant.crude_mix, no_vacuum, crude, leading)


@lru_cache(maxsize=256)  # 0.02 MB each. A run of every site needs 124
def _tabulate(stamp: int, kind: str, type_id: str, region_id: str, diesel_pct: float, mix: tuple, no_vacuum: bool, crude: str | None, leading: tuple[tuple[str, float], ...]) -> _Table:
    outline = Plant(type_id, "", kind, region_id, {"FCC": 1.0, "VDU": 0.0 if no_vacuum else 1.0}, 0.0, crude_mix=mix)
    given = dict(leading)
    known = {**_general(stamp, kind, type_id, region_id, no_vacuum, tuple((k, v) for k, v in leading if k != "residue_carbon")), **_crude_part(crude_record(outline, crude), given.get("residue_carbon"))}
    known["hydrocracker_distillate_feed"] = replace(known["hydrocracker_distillate_feed"], value=diesel_pct)
    groups = _grouped(tuple(known))
    value = {k: p.value for k, p in known.items()}
    for prefix in ("cut.", "lpg."):         # the assays are rounded, so their parts add up to 99.99 or 100.01
        total = sum(value[k] for k in groups[prefix])
        value |= {k: 100 * value[k] / total for k in groups[prefix]}
    return _Table(known, value, groups)


@lru_cache(maxsize=8)
def _grouped(ids: tuple[str, ...]) -> dict[str, tuple[str, ...]]:
    """Settings that share a total, by the start of their ids."""
    return {p: tuple(k for k in ids if k.startswith(p)) for p in ("cut.", "lpg.", *(f"yield.{r}." for r in RECIPES))}


def _made(pid: str, group: str, name: str, v: Mapping, process: str | None = None, note: str | None = None) -> Parameter:
    return Parameter(pid, group, name, float(v["mid"]), v.get("low"), v.get("high"), v.get("unit", "%"), v.get("basis", "assumption"), v.get("source_id"), note or v.get("note"), process)


def _crude_part(record: dict, carbon: float | None = None) -> dict[str, Parameter]:
    """The numbers that depend on the crude: its cuts, and the coker yields that follow from its residue."""
    rows = [_made(f"cut.{cut}", "crude", name, record["yields"][cut]) for cut, name in CUTS.items()]
    for swing, name in (("naphtha_325_375F", "Heavy end of naphtha, 325 to 375 °F"), ("distillate_500_550F", "Light end of diesel, 500 to 550 °F"), ("gasoil_650_700F", "Light end of gasoil, 650 to 700 °F")):
        rows.append(_made(f"swing.{swing}", "crude", name, record["swing_cuts"][swing]))
    rows.append(_made("residue_carbon", "crude", "Carbon residue of the vacuum residue", record["residue_carbon_wt_pct"]))
    lib = library()
    rows += _yield_lines("COKER", lib.mode("COKER", "medium_sour_residue"), _coker(lib, rows[-1].value if carbon is None else carbon))
    return {r.id: r for r in rows}


def _yield_lines(recipe: str, mode: dict, rows: Mapping[str, dict]) -> list[Parameter]:
    """The yields of one unit and the volume that it gains."""
    unit, _, tail = RECIPES[recipe]
    total, gain = sum(v["mid"] for v in rows.values()), mode["volume_gain"]
    lines = [_made(f"yield.{recipe}.{stream}", "yields", f"{v['name']}{tail}", v, unit) for stream, v in rows.items()]
    return [*lines, _made(f"gain.{recipe}", "yields", f"Volume gain{tail}", {**gain, "mid": total - 100, "low": min(gain["low"], total - 100), "high": max(gain["high"], total - 100)}, unit)]


@lru_cache(maxsize=96)  # 0.07 MB each
def _general(stamp: int, kind: str, type_id: str, region_id: str, no_vacuum: bool, leading: tuple[tuple[str, float], ...]) -> dict[str, Parameter]:
    """Every parameter of a kind of plant in a region, with the region's average crude. Shared by all sites of the region, so do not change it."""
    plant = Plant(type_id, "", kind, region_id, {"FCC": 1.0, "VDU": 0.0 if no_vacuum else 1.0}, 0.0)
    lib, given = library(), dict(leading)
    region = lib.regions.get(plant.region, {})
    out: dict[str, Parameter] = {}

    def add(pid: str, group: str, name: str, v: Mapping, process: str | None = None, note: str | None = None) -> None:
        out[pid] = _made(pid, group, name, v, process, note)

    whose = f"Average of {in_text(plant.region)} in 2025." if plant.kind != "type" else None
    joined = lambda v: f"{whose} {v.get('note') or ''}".strip() if whose else v.get("note")

    # Operation
    load = region.get("crude_load") if plant.kind != "type" else None
    add("load.CDU", "operation", "Crude unit: usual load", load or lib.units["CDU"]["typical_load"], "CDU", joined(load) if load else None)
    for u in UNITS:
        if u != "CDU":
            own = _regional_load(lib, plant.region, u) if plant.kind != "type" else None
            v = own or lib.units[u]["typical_load"]
            add(f"load.{u}", "operation", f"{UNITS[u]}: usual load", v, u, joined(v) if own else None)
        add(f"most.{u}", "operation", f"{UNITS[u]}: highest load that it can hold", lib.units[u]["max_sustained_load"], u)
    feed = {"low": 0.0, "mid": 0.0, "high": 100.0, "unit": "% of hydrocracker feed", "basis": "published", "source_id": "eia_refcap_2026"}
    add("hydrocracker_distillate_feed", "operation", "Hydrocracker: share of diesel-range feed", feed, "HCU", "From EIA's capacity lines for distillate, gasoil and residue.")
    add("hydrocracker_naphtha_share", "operation", "Hydrocracker: share that runs for naphtha instead of diesel", region.get("hydrocracker_naphtha_mode_share") if plant.kind != "type" and region else lib.units["HCU"]["settings"]["naphtha_mode_share"], "HCU")
    add("fcc_diesel_share", "operation", "Catalytic cracker: share that runs for diesel instead of gasoline", {"low": 0, "mid": 0, "high": 100, "unit": "% of feed", "basis": "assumption"}, "FCC",
        "The model assumes gasoline service, as the reference run does. The yields for diesel service are EIA's.")
    add("reformate_octane", "operation", "Reformer: octane of reformate", {"low": 90, "mid": 100, "high": 100, "unit": "research octane", "basis": "assumption"}, "REFORMER",
        "EIA gives yields at 90, 95 and 100. The model reads between them. Lower octane gives more reformate and less hydrogen.")
    asphalt = (region.get("asphalt_load") if plant.kind != "type" else None) or lib.settings["asphalt_load"]
    add("asphalt_load", "operation", "Asphalt plant: usual load", asphalt)
    add("gain.extra", "operation", "Extra volume gain of the whole plant, or loss if negative", {"low": -1, "mid": 0, "high": 1, "unit": "% of crude", "basis": "assumption"}, None,
        "The yields of each unit already hold its gain. This setting adds to every cut of the crude unit, so all products change by about the same share. The range is BARREL's.")

    # Crude
    of_crude = _crude_part(crude_record(plant))
    out |= {k: p for k, p in of_crude.items() if p.group == "crude"}
    for gas, v in lib.units["CDU"]["settings"]["lpg_split"].items():
        if isinstance(v, dict):
            add(f"lpg.{gas}", "crude", f"{gas.replace('_', ' ').capitalize()} in the propane and butane cut", v)

    # Yields
    naphtha, light, octane = (given.get(k, out[k].value) for k in ("hydrocracker_naphtha_share", "fcc_diesel_share", "reformate_octane"))
    for recipe, (unit, mode, tail) in RECIPES.items():
        if recipe == "COKER":
            out |= {k: p for k, p in of_crude.items() if p.group == "yields"}
            continue
        first = lib.mode(unit, mode)
        mix = [(first, 1.0)]
        if recipe == "HCU":
            mix = [(first, 1 - naphtha / 100), (lib.mode(unit, "naphtha"), naphtha / 100)]
        elif recipe == "FCC":
            mix = [(first, 1 - light / 100), (lib.mode(unit, "distillate"), light / 100)]
        elif recipe == "REFORMER":
            mix = _between(lib, octane)
        out |= {p.id: p for p in _yield_lines(recipe, first, _blend(mix))}
        need = [(m["hydrogen"]["volume_pct"], w) for m, w in mix if "hydrogen" in m and "volume_pct" in m["hydrogen"]]
        if need:
            v = need[0][0]
            add(f"hydrogen.{recipe}", "yields", f"Hydrogen that it uses{tail}", {**v, **{k: sum(h[k] * w for h, w in need) for k in ("low", "mid", "high")}}, unit)
    for mode, label in (("butylene", "butylenes"), ("propylene", "propylene")):
        m = lib.mode("ALKY", mode)
        for part, amount in m["feed_per_barrel_of_product"].items():
            add(f"alkylation.{mode}.{part}", "yields", f"{part.capitalize()} for a barrel of alkylate from {label}", {"mid": amount, "low": None, "high": None, "unit": "barrels", "basis": m["basis"], "source_id": m["source_id"]}, "ALKY")

    # Blending
    jet = (region.get("jet_share_of_middle_distillate") if plant.kind != "type" else None) or lib.settings["jet_share_of_middle_distillate"]
    add("jet_share", "blending", "Share of jet in the output of jet and diesel", jet, None, joined(jet))
    for pid, key, name in _BLENDING:
        add(pid, "blending", name, lib.settings[key])
    if plant.kind == "refinery" and not plant.capacity["VDU"] > 0:
        v = lib.settings["fcc_residue_feed_max"]
        add("fcc_residue", "blending", "Most residue in catalytic cracker feed", {**v, "mid": v["high"]}, "FCC", "This site has a catalytic cracker and no vacuum unit, so it cracks the bottoms of its crude unit. They are mostly gasoil, and the limit counts only the vacuum residue in them. The model uses the top of the published range.")
    add("propylene_to_alkylation", "blending", "Propylene that goes to alkylation", lib.units["ALKY"]["settings"]["propylene_share_to_alkylation"], "ALKY")
    limits = lib.raw["blending"]["constraints"]
    add("octane_min", "blending", "Lowest octane of the gasoline", (region.get("gasoline_octane_min") if plant.kind != "type" else None) or limits["gasoline_octane_min"])
    add("vapor_pressure_max", "blending", "Highest vapor pressure of the gasoline", limits["gasoline_rvp_model_max"])
    quality = {c["stream"]: c for c in lib.raw["blending"]["component_properties"]}
    for stream, name in _COMPONENTS.items():
        rows = [(quality[f"reformate_{m['id'][4:]}"], w) for m, w in _between(lib, octane)] if stream == "reformate" else [(quality[stream], 1.0)]
        for pid, key, what in (("octane", "octane_r_plus_m_over_2", "octane"), ("vapor_pressure", "rvp_psi", "vapor pressure")):
            v = rows[0][0][key]
            add(f"{pid}.{stream}", "blending", f"{name}: {what}", {**v, **{k: sum(r[key][k] * w for r, w in rows) for k in ("low", "mid", "high")}})

    # Purchases
    usual = lib.raw["blending"]["purchased_feeds_us_2025"] if plant.kind == "type" else region.get("purchased_feeds", {})
    for f in ("heavy_gasoils", "isobutane", "normal_butane", "natural_gasoline"):
        v = usual.get(f) or {"mid": 0.0}
        if plant.kind == "refinery" or (plant.kind == "type" and plant.id != "us_average"):
            v = {"low": min(0.0, v["mid"]), "mid": 0.0, "high": max(0.0, v["mid"]), "unit": "% of crude input", "basis": "assumption"}
            add(f"buy.{f}", "purchases", f"{FEEDS[f]} bought", v, None, NOT_KNOWN if plant.kind == "refinery" else "An average plant of one type buys nothing until you set it.")
        else:
            add(f"buy.{f}", "purchases", f"{FEEDS[f]} bought", v, None, joined(v))

    one = plant.kind == "refinery"
    add("missing_feed", "purchases", "Gasoil that the crackers lack and the plant buys", {"low": 0, "mid": 100 if one else 0, "high": 100, "unit": "% of the missing gasoil", "basis": "assumption"}, None,
        "EIA reports how full the crackers of a region run on average. A site with too little gasoil for that load must buy some. BARREL has no source for the volume." if one
        else "The model already uses the net purchases that EIA reports for the region." if plant.kind == "region" else "An average plant of one type buys nothing until you set it.")

    # Outages
    rules = lib.raw["outages"]
    add("spare_capacity", "outage", "Spare capacity that other units can use", rules["settings"]["spare_capacity_usable_pct"])
    add("outage_purchases", "outage", "Lost feed that the plant buys when the crude or vacuum unit stops", rules["settings"]["intermediate_purchases_pct"])
    add("replacement_hydrogen", "outage", "Reformer hydrogen that other sources replace", lib.settings["replacement_hydrogen"])
    add("outage_octane_min", "outage", "Lowest octane of the gasoline during an outage", {**rules["settings"]["outage_gasoline_octane_min"], "mid": given.get("octane_min", out["octane_min"].value)})
    for row in rules["units"]:
        if row["unit"] != "CDU":
            add(f"crude_cut.{row['unit']}", "outage", f"{UNITS[row['unit']]}: crude not run for each barrel of lost feed", row["crude_run_cut"], row["unit"])
    return out


def in_text(region: str) -> str:
    """The name of a region inside a sentence: "the Gulf Coast (PADD 3)"."""
    return "the Rocky Mountain region (PADD 4)" if region == "P4" else f"the {REGION_NAMES.get(region, region)}"


def in_place(region: str) -> str:
    """Where something is: "on the Gulf Coast (PADD 3)", "in the Midwest (PADD 2)"."""
    return f"{'on' if region in ('P1', 'P3', 'P5') else 'in'} {in_text(region)}"


def month(date: str) -> str:
    """A month of the process file in words: "2026-04" is "April 2026"."""
    return f"{pd.Timestamp(date):%B %Y}"


def _regional_load(lib: Library, region: str, unit: str) -> dict | None:
    """The average load of a unit in 2025. A district without a figure uses its PADD."""
    padd = "P1" if region in ("RD_EC", "RD_AP") else f"P{region[3]}" if region.startswith("RD_") else region
    for r in (region, padd):
        v = lib.regions.get(r, {}).get("unit_loads", {}).get(unit)
        if v and v.get("mid") is not None:
            return v
    return None


def crude_record(plant: Plant, crude: str | None = None) -> dict:
    """The crude that a run uses: the one that the user chose, or the average crude of the plant's region."""
    lib = library()
    usual = lib.regions.get(plant.region, {}).get("crude_id", "us_average_2025")
    if crude is None and plant.crude_note:
        return {**lib.crudes[plant.crude_mix[0][0] if plant.crude_mix else usual], "note": plant.crude_note, "basis": "assumption"}
    if crude is None and plant.crude_mix and plant.crude_mix != ((usual, 1.0),):
        return _mixed(lib.stamp, plant.crude_mix, plant.region)
    crude = crude or usual
    if crude not in lib.crudes:
        raise ValueError(f"The process model has no crude called {crude}. Choose from {', '.join(lib.crudes)}.")
    return lib.crudes[crude]


@lru_cache(maxsize=256)
def _mixed(stamp: int, mix: tuple[tuple[str, float], ...], region: str) -> dict:
    """A blend of crudes from the process file. Volumes mix in a straight line, sulfur by weight and carbon residue by volume of residue."""
    rows = [(library().crudes[c], share) for c, share in mix]
    points = ("low", "mid", "high")
    kind = lambda c: f"average crude of {in_text(region)}" if c["kind"] == "blend" else f"{'light sweet' if c['id'] == LIGHT_CRUDE else 'heavy sour'} crude, with the assay of {c['name'].split(',')[0]}"
    whole = mix == ((LIGHT_CRUDE, 1.0),)
    why = "The site has little or no coker and asphalt capacity, so it needs a crude with little residue." if whole else "The mix fits the coker and the asphalt plant of the site."
    note = f"BARREL's estimate: {kind(rows[0][0]) if whole else ' and '.join(f'{100 * w:.0f}% {kind(c)}' for c, w in rows)}. {why} {NO_CRUDE_SOURCE}"
    made = lambda v, **values: {**v, **values, "basis": "assumption", "note": note}
    cuts = {k: made(rows[0][0]["yields"][k], **{p: sum(c["yields"][k][p] * w for c, w in rows) for p in points}) for k in CUTS}
    swings = {k: made(v, **{p: sum(c["swing_cuts"][k][p] * w for c, w in rows) for p in points}) for k, v in rows[0][0]["swing_cuts"].items()}
    weight = [w * c["yields"]["vacuum_residue"]["mid"] for c, w in rows]
    carbon = made(rows[0][0]["residue_carbon_wt_pct"], **{p: sum(c["residue_carbon_wt_pct"][p] * x for (c, _), x in zip(rows, weight)) / sum(weight) for p in points})
    density = [141.5 / (131.5 + c["api_gravity"]["mid"]) for c, _ in rows]
    heavy = sum(d * w for d, (_, w) in zip(density, rows))
    gravity, sulfur = 141.5 / heavy - 131.5, sum(c["sulfur_wt_pct"]["mid"] * d * w for d, (c, w) in zip(density, rows)) / heavy
    exact = lambda v, x: made(v, low=x, mid=x, high=x)
    parts: dict[str, float] = {}
    for c, w in rows:
        for part, x in (c.get("blend_weights_pct") or {c["id"]: 100.0}).items():
            parts[part] = parts.get(part, 0.0) + w * x
    return {"id": "fitted", "name": "Crude that fits this site's units", "crude_type": "estimate", "kind": "blend", "yields": cuts, "swing_cuts": swings, "residue_carbon_wt_pct": carbon,
            "api_gravity": exact(rows[0][0]["api_gravity"], gravity), "sulfur_wt_pct": exact(rows[0][0]["sulfur_wt_pct"], sulfur), "blend_weights_pct": parts, "note": note, "basis": "assumption", "source_id": None}


def _blend(mix: list[tuple[dict, float]]) -> dict[str, dict]:
    """Yields of a unit that splits its time between several ways of working."""
    out: dict[str, dict] = {}
    for mode, weight in mix:
        for p in mode["products"]:
            row = out.setdefault(p["stream"], {**p["yield"], "name": p["name"], "low": 0.0, "mid": 0.0, "high": 0.0})
            for k in ("low", "mid", "high"):
                row[k] += p["yield"][k] * weight
    return out


def _between(lib: Library, octane: float) -> list[tuple[dict, float]]:
    """The two reformer yield sets on either side of an octane number, with their weights."""
    if not 90 <= octane <= 100:
        raise ValueError("The octane of reformate must be between 90 and 100. EIA gives no yields outside that range.")
    low = 95 if octane >= 95 else 90
    weight = (octane - low) / 5
    return [(lib.mode("REFORMER", f"ron_{low}"), 1 - weight), (lib.mode("REFORMER", f"ron_{low + 5}"), weight)]


def _coker(lib: Library, carbon: float) -> dict[str, dict]:
    """Coker yields from the carbon residue of the feed. The range covers EIA's lightest and heaviest residue."""
    unit = lib.units["COKER"]
    rule, sets = unit["residue_quality_rule"], [{p["stream"]: p["yield"]["mid"] for p in m["products"]} for m in unit["modes"]]
    out = {}
    for p in lib.mode("COKER", "medium_sour_residue")["products"]:
        line = rule["lines"].get(p["stream"])
        value = max(0.0, line["a"] + line["b"] * carbon) if line else p["yield"]["mid"]
        spread = [s[p["stream"]] for s in sets] + [value]
        out[p["stream"]] = {**p["yield"], "name": p["name"], "mid": value, "low": min(spread), "high": max(spread), "note": rule["statement"] if line else p["yield"].get("note")}
    return out


def coker_yields(carbon: float) -> dict[str, float]:
    """Coker yields in percent of feed, from the carbon residue of the feed."""
    return {stream: v["mid"] for stream, v in _coker(library(), carbon).items()}


# ---------------------------------------------------------------------------
# Settings and results
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Settings:
    """What the user controls. Everything left out keeps its usual value."""

    utilization: float | None = None        # crude run as a share of calendar-day capacity. None: the region's average of 2025
    crude: str | None = None                # id of a crude in the process file. None: the average crude of the region
    availability: Mapping[str, float] = field(default_factory=dict)     # share of a unit that still runs, 0 to 1
    overrides: Mapping[str, float] = field(default_factory=dict)        # parameter id: value


@dataclass(frozen=True)
class Stream:
    """One movement from a unit to another unit or to a product."""

    source: str
    target: str
    material: str
    kbd: float

    @property
    def id(self) -> str:
        return f"{self.source}>{self.target}:{self.material}"

    @property
    def name(self) -> str:
        return MATERIALS[self.material][0]

    @property
    def group(self) -> str:
        return MATERIALS[self.material][1]


@dataclass(frozen=True)
class UnitRun:
    """What one unit does in a run. Rates are kb/d."""

    id: str
    charge: float               # feed, or product for alkylation and isomerization
    capacity: float             # EIA's stream-day capacity
    available: float            # what is left of it in an outage
    limit: float                # the most that the model sends to the unit. The crude unit runs what the user or EIA's utilization asks for
    waiting: float              # feed that found no room in the unit
    gain: float                 # volume made minus volume used

    @property
    def name(self) -> str:
        return UNITS[self.id]

    @property
    def load(self) -> float | None:
        """Charge in percent of the reported capacity, or None if EIA lists no such unit."""
        return 100 * self.charge / self.capacity if self.capacity > 0 else None

    @property
    def bottleneck(self) -> bool:
        """The unit is as full as the model allows while more feed waits, or it runs above the load that it can hold."""
        return self.capacity > 0 and (self.waiting > max(0.05, 0.001 * self.capacity) and self.charge >= 0.999 * self.limit or self.overloaded)

    @property
    def overloaded(self) -> bool:
        return self.id == "CDU" and self.charge > 1.001 * self.limit > 0


@dataclass(frozen=True)
class Balance:
    """Volumes in and out, kb/d. ``feed + purchases + gain = products + losses``."""

    feed: float                 # crude
    purchases: float            # other feeds bought, and hydrogen
    gain: float                 # products take more space than the oil they come from. From the yields of each unit
    products: float             # everything for sale. From the streams
    losses: float               # fuel gas and catalyst coke that the plant burns

    @property
    def residual(self) -> float:
        """Must be zero. The gain comes from the units and the products from the streams, so this checks one against the other."""
        return self.feed + self.purchases + self.gain - self.products - self.losses


@dataclass(frozen=True)
class Result:
    plant: Plant
    settings: Settings
    utilization: float                  # share of calendar-day capacity before any outage
    products: dict[str, float]          # kb/d by product id
    streams: list[Stream]               # always the same streams in the same order, also when they are empty
    units: list[UnitRun]
    balance: Balance
    purchased: dict[str, float]         # kb/d by feed
    high_sulfur: float                  # part of DISTILLATE that no hydrotreater had room for
    octane: float | None                # of the gasoline, (R+M)/2 before ethanol
    vapor_pressure: float | None        # psi
    butane_pct: float | None            # share of the gasoline
    outside: tuple[str, ...]            # ids of the user's values that lie outside the published range
    cuts: dict[str, float]              # what the crude splits into, percent of crude

    def unit(self, unit: str) -> UnitRun:
        return next(u for u in self.units if u.id == unit)


# ---------------------------------------------------------------------------
# One pass through the plant
# ---------------------------------------------------------------------------
@dataclass
class _Case:
    """What a pass needs, per 100 barrels of normal crude. Shares run from 0 to 1."""

    value: dict[str, float]                 # parameter id: value in use
    yields: dict[str, dict[str, float]]     # recipe: stream: barrels per barrel of feed
    capacity: dict[str, float]              # stream-day capacity
    usual: dict[str, float]                 # feed at the usual load
    most: dict[str, float]                  # feed at the highest load that the unit can hold
    asphalt: float                          # asphalt at the usual load
    lost: dict[str, float]                  # share of each unit that is out
    limited: frozenset[str] = frozenset()   # units whose highest load the user set
    held_back: float = 0.0                  # crude that the user's limit on the crude unit keeps out

    def share(self, name: str) -> float:
        return self.value[name] / 100


def _room(spare: float, lacks: float) -> float:
    """How much of a stream a blend can take. ``spare`` is what the blend has above its limit, ``lacks`` what one barrel of the stream lacks against it. A stream that lacks nothing always fits."""
    return max(0.0, spare / lacks) if lacks > 1e-9 else np.inf


class _Pass:
    """Crude in, products out. Every movement is written down in ``moves``, in the same order each time."""

    def __init__(self, case: _Case, normal: "_Pass | None" = None):
        self.case, self.normal = case, normal
        self.moves: dict[tuple[str, str, str], float] = {}
        self.feed = dict.fromkeys(UNITS, 0.0)
        self.waiting = dict.fromkeys(UNITS, 0.0)
        self.gain = dict.fromkeys(UNITS, 0.0)
        self.bought = dict.fromkeys(FEEDS, 0.0)
        self.hydrogen = dict.fromkeys(UNITS, 0.0)
        self.propane = self.isobutane = self.butane = 0.0
        self._limits()
        self._crude_unit()
        self._residue()
        self._gasoil()
        self._distillate_treating()
        self._naphtha()
        self._alkylation()
        self._isomerization()
        self._gasoline()
        self._jet_and_diesel()
        self._gas_plant()
        self._hydrogen_system()

    # -- helpers ---------------------------------------------------------------
    def _send(self, source: str, target: str, material: str, volume: float) -> None:
        key = (source, target, material)
        self.moves[key] = self.moves.get(key, 0.0) + volume

    def _spread(self, sources: Mapping[str, float], targets: Iterable[tuple[str, float]], material: str) -> None:
        """Share a tank among several takers. Each taker gets the same mix of sources."""
        total = sum(sources.values())
        for target, volume in targets:
            for source, part in sources.items():
                self._send(source, target, material, volume * part / total if total > 0 else 0.0)

    def _process(self, unit: str, feed: float, *parts: tuple[str, float]) -> dict[str, float]:
        """Run feed through a unit. ``parts`` gives the share of each yield set. Gas, butanes and sulfur leave here, the caller sends the rest."""
        made: dict[str, float] = {}
        for recipe, share in parts:
            for stream, y in self.case.yields[recipe].items():
                made[stream] = made.get(stream, 0.0) + feed * share * y
            self.hydrogen[unit] += feed * share * self.case.value.get(f"hydrogen.{recipe}", 0.0) / 100
        self.feed[unit] = feed
        self.gain[unit] = sum(made.values()) - feed - self.hydrogen[unit]
        self.propane += made.get("propane", 0.0)
        self.isobutane += made.get("isobutane", 0.0)
        self.butane += made.get("normal_butane", 0.0)
        self._send(unit, "GAS", "light_ends", made.get("propane", 0.0) + made.get("isobutane", 0.0) + made.get("normal_butane", 0.0))
        self._send(unit, "FUEL", "fuel_gas", made.get("fuel_gas", 0.0))
        self._send(unit, "OTHER", "hydrogen_sulfide", made.get("hydrogen_sulfide", 0.0))
        return made

    # -- steps -----------------------------------------------------------------
    def _limits(self) -> None:
        """How much each unit can take, and how much crude the plant runs."""
        c, normal = self.case, self.normal
        self.limit = dict(c.most)
        self.crude = 100.0
        if normal:
            # A unit that still runs can take part of the gap between its normal feed and its highest load.
            spare = lambda u: normal.feed[u] + c.share("spare_capacity") * max(0.0, c.most[u] - normal.feed[u]) if u in CONVERSION else c.most[u]
            self.limit = {u: (1 - c.lost.get(u, 0.0)) * spare(u) for u in UNITS}
            spare_feed = normal.missing         # gasoil that the plant only buys to fill its crackers. It stops buying before it cuts crude
            for u in c.lost:
                if u != "CDU":
                    homeless = max(0.0, normal.feed[u] - self.limit[u])
                    if u in ("FCC", "HCU"):
                        homeless, spare_feed = max(0.0, homeless - spare_feed), max(0.0, spare_feed - homeless)
                    self.crude -= c.value[f"crude_cut.{u}"] * homeless
            if "CDU" in c.lost:
                self.crude = min(self.crude, 100 * (1 - c.lost["CDU"]))
            self.crude = max(0.0, self.crude)
        self.usual = {u: min(c.usual[u], self.limit[u]) for u in UNITS}
        # The plant buys part of the feed that the units behind a stopped crude or vacuum unit lose.
        self.refill = c.share("outage_purchases") if normal and ("CDU" in c.lost or "VDU" in c.lost) else 0.0

    def _crude_unit(self) -> None:
        c, extra = self.case, self.case.share("gain.extra")
        k = self.scale = self.crude / 100 * (1 + extra)
        self._send("CRUDE", "CDU", "crude", self.crude)
        self.feed["CDU"], self.gain["CDU"] = self.crude, self.crude * extra
        self.waiting["CDU"] = c.held_back
        self.cut = {name: c.value[f"cut.{name}"] * k for name in CUTS}
        to_jet = min(self.cut["heavy_naphtha"], c.value["swing.naphtha_325_375F"] * k * c.share("naphtha_to_jet"))
        to_diesel = min(self.cut["atmospheric_gasoil"], c.value["swing.gasoil_650_700F"] * k * c.share("gasoil_to_diesel"))
        self.cut["heavy_naphtha"] -= to_jet
        self.cut["kerosene"] += to_jet
        self.cut["atmospheric_gasoil"] -= to_diesel
        self.cut["diesel"] += to_diesel
        lpg = self.cut["lpg"]
        self.propane += lpg * c.share("lpg.propane")
        self.isobutane += lpg * c.share("lpg.isobutane")
        self.butane += lpg * c.share("lpg.normal_butane")
        self._send("CDU", "GAS", "light_ends", lpg)

    def _residue(self) -> None:
        """Vacuum unit, asphalt and coker. What they cannot take is fuel oil, unless the catalytic cracker has room for it."""
        c = self.case
        bottom = self.cut["vacuum_gasoil"] + self.cut["vacuum_residue"]
        vacuum = min(bottom, self.limit["VDU"])
        part = vacuum / bottom if bottom > 0 else 0.0
        self.vacuum_gasoil, residue = self.cut["vacuum_gasoil"] * part, self.cut["vacuum_residue"] * part
        self.feed["VDU"], self.waiting["VDU"] = vacuum, bottom - vacuum
        self._send("CDU", "VDU", "residue", vacuum)
        asphalt = min(residue, c.asphalt)
        self._send("VDU", "ASPHALT", "residue", asphalt)
        residue -= asphalt
        if self.refill:
            self.bought["residue"] = self.refill * max(0.0, min(self.normal.feed["COKER"], self.limit["COKER"]) - residue)
        coked = min(residue + self.bought["residue"], self.limit["COKER"])
        self._send("VDU", "COKER", "residue", coked - self.bought["residue"])
        self._send("MARKET", "COKER", "residue", self.bought["residue"])
        made = self._process("COKER", coked, ("COKER", 1.0))
        self._send("COKER", "COKE", "petroleum_coke", made["petroleum_coke"])
        self.coker_gasoil, self.coker_diesel, self.coker_naphtha = made["coker_gasoil"], made["coker_distillate"], made["coker_naphtha"]
        self.waiting["COKER"] = residue + self.bought["residue"] - coked
        self.fuel_oil = {"CDU": bottom - vacuum, "VDU": self.waiting["COKER"]}

    def _gasoil(self) -> None:
        """Hydrocracker and catalytic cracker. They share the gasoil, and light cycle oil returns to the hydrocracker, so the split needs a few rounds."""
        c, y = self.case, self.case.yields
        usual, most = self.usual["HCU"], self.limit["HCU"]
        if self.normal and (c.lost.get("REFORMER") or c.lost.get("HDT_NAPHTHA")):
            # Without the reformer's hydrogen the hydrocracker must slow down.
            before = self.normal.feed["REFORMER"]
            after = min(before, self.usual["REFORMER"] * (1 - c.lost.get("HDT_NAPHTHA", 0.0)))
            need = c.value["hydrogen.HCU"] / 100
            less = (before - after) * y["REFORMER"]["hydrogen"] * (1 - c.share("replacement_hydrogen")) / need if need > 0 else 0.0
            usual, most = max(0.0, usual - less), max(0.0, most - less)

        buy = c.value["buy.heavy_gasoils"]
        own = {"CDU": self.cut["atmospheric_gasoil"], "VDU": self.vacuum_gasoil, "COKER": self.coker_gasoil}
        bought, sold = max(0.0, buy), min(max(0.0, -buy), sum(own.values()))
        gasoil = sum(own.values()) + bought - sold
        for_diesel, kept, room = c.share("hydrocracker_distillate_feed"), y["HDT_GASOIL"]["treated_product"], self.limit["HDT_GASOIL"]
        # The limit on residue in cracker feed is about vacuum residue. A site without a vacuum unit cracks the whole bottoms of its crude unit, and most of that is gasoil.
        bottom = self.cut["vacuum_gasoil"] + self.cut["vacuum_residue"]
        real = 1.0 if c.capacity["VDU"] > 0 or not bottom > 0 else self.cut["vacuum_residue"] / bottom
        most_residue, fuel_oil, cycle_oil = min(1.0, c.share("fcc_residue") / real) if real > 0 else 1.0, sum(self.fuel_oil.values()), 0.0
        if self.normal:
            self.missing = self.normal.missing
        else:
            wanted = usual * (1 - for_diesel) + self.usual["FCC"] - min(fuel_oil, most_residue * self.usual["FCC"])
            self.missing = c.share("missing_feed") * max(0.0, wanted - gasoil)
        bought, gasoil = bought + self.missing, gasoil + self.missing
        if self.refill:
            lost = max(0.0, self.normal.feed["FCC"] - self.limit["FCC"])
            extra = self.refill * max(0.0, self.normal.gasoil_used - lost - gasoil)
            bought, gasoil = bought + extra, gasoil + extra
        most_raw = self.limit["FCC"] / kept if self.limit["FCC"] / kept <= room else self.limit["FCC"] + room * (1 - kept)      # treating shrinks the feed a little
        for _ in range(60):
            distillate = self.cut["diesel"] + self.coker_diesel + cycle_oil
            hydrocracked = min(usual * for_diesel, distillate)
            to_hydrocracker = min(usual - usual * for_diesel, gasoil)
            raw = min(gasoil - to_hydrocracker, most_raw)
            cracked = raw - min(raw, room) * (1 - kept)
            residue = max(0.0, min(self.usual["FCC"] - cracked, fuel_oil, most_residue / (1 - most_residue) * cracked if most_residue < 1 else fuel_oil))
            cracked += residue
            left = gasoil - to_hydrocracker - raw
            more = min(left, max(0.0, most - hydrocracked - to_hydrocracker))
            to_hydrocracker, left = to_hydrocracker + more, left - more
            next_oil = cracked * y["FCC"]["light_cycle_oil"]
            if abs(next_oil - cycle_oil) < 1e-9:
                break
            cycle_oil = next_oil
        self.gasoil_used = to_hydrocracker + raw
        self.left_gasoil = left
        if self.normal:                     # buy less before selling what is left over
            less = min(bought, max(0.0, left - self.normal.left_gasoil))
            bought, left = bought - less, left - less
        self.bought["heavy_gasoils"] = bought

        treated = min(raw, room)
        self._spread({**own, "MARKET": bought}, (("HCU", to_hydrocracker), ("HDT_GASOIL", treated), ("FCC", raw - treated), ("GASOIL_SALES", left + sold)), "gasoil")
        self.waiting["HDT_GASOIL"], self.waiting["HCU"], self.waiting["FCC"] = raw - treated, left, left
        self._spread(self.fuel_oil, (("FCC", residue), ("RESID", fuel_oil - residue)), "residue")

        made = self._process("HDT_GASOIL", treated, ("HDT_GASOIL", 1.0))
        self._send("HDT_GASOIL", "FCC", "treated_gasoil", made["treated_product"])
        self.side_naphtha = {"HDT_GASOIL": made["naphtha"]}

        made = self.fcc = self._process("FCC", cracked, ("FCC", 1.0))
        self._send("FCC", "GASOLINE", "fcc_gasoline", made["fcc_gasoline"])
        self._send("FCC", "FUEL", "catalyst_coke", made["catalyst_coke"])
        self._send("FCC", "RESID", "slurry_oil", made["slurry_oil"] * (1 - c.share("slurry_to_other")))
        self._send("FCC", "OTHER", "slurry_oil", made["slurry_oil"] * c.share("slurry_to_other"))

        # The hydrocracker takes cracked oil first, because no other unit upgrades it as well.
        self.hcu = self._process("HCU", hydrocracked + to_hydrocracker, ("HCU", 1.0))
        cracked_oil = {"COKER": self.coker_diesel, "FCC": made["light_cycle_oil"]}
        first = min(hydrocracked, sum(cracked_oil.values()))
        rest = 1 - first / sum(cracked_oil.values()) if sum(cracked_oil.values()) > 0 else 0.0
        self._send("COKER", "HCU", "distillate", self.coker_diesel * (1 - rest) if first else 0.0)
        self._send("FCC", "HCU", "light_cycle_oil", made["light_cycle_oil"] * (1 - rest) if first else 0.0)
        self._send("CDU", "HCU", "distillate", hydrocracked - first)
        self.cracked_oil = {k: v * rest if first else v for k, v in cracked_oil.items()}
        self.straight_oil = self.cut["diesel"] - (hydrocracked - first)

    def _distillate_treating(self) -> None:
        """Diesel and kerosene hydrotreaters."""
        easy, hard = self.straight_oil, sum(self.cracked_oil.values())
        total = easy + hard
        treated = min(total, self.limit["HDT_DIESEL"])
        part = treated / total if total > 0 else 0.0
        share = min(1.0, hard / total) if total > 0 else 0.0
        self.high_sulfur = total - treated
        self.waiting["HDT_DIESEL"] = self.high_sulfur
        for target, portion in (("HDT_DIESEL", part), ("DISTILLATE", 1 - part)):
            self._send("CDU", target, "distillate", easy * portion)
            self._send("COKER", target, "distillate", self.cracked_oil["COKER"] * portion)
            self._send("FCC", target, "light_cycle_oil", self.cracked_oil["FCC"] * portion)
        made = self._process("HDT_DIESEL", treated, ("HDT_DIESEL", 1 - share), ("HDT_DIESEL_CRACKED", share))
        self.treated_diesel = made["treated_product"]
        self.side_naphtha["HDT_DIESEL"] = made["naphtha"]
        # Only straight-run diesel holds light ends for jet. The share of it that is treated can move.
        self.light_diesel = self.case.value["swing.distillate_500_550F"] * self.scale * self.case.share("diesel_to_jet") * (treated / (total + self._hydrocracked_oil()) if total + self._hydrocracked_oil() > 0 else 0.0)
        self.spare_treating = max(0.0, self.limit["HDT_DIESEL"] - treated)

        kerosene = self.cut["kerosene"]
        treated = min(kerosene, self.limit["HDT_KERO"])
        self.raw_kerosene = self.waiting["HDT_KERO"] = kerosene - treated
        self._send("CDU", "HDT_KERO", "kerosene", treated)
        made = self._process("HDT_KERO", treated, ("HDT_KERO", 1.0))
        self.treated_kerosene = made["treated_product"]
        self.side_naphtha["HDT_KERO"] = made["naphtha"]

    def _hydrocracked_oil(self) -> float:
        """Diesel-range oil that went to the hydrocracker."""
        return sum(self.moves[k] for k in (("COKER", "HCU", "distillate"), ("FCC", "HCU", "light_cycle_oil"), ("CDU", "HCU", "distillate")))

    def _naphtha(self) -> None:
        """Naphtha hydrotreater and reformer. Coker naphtha goes to treating first."""
        easy = {"CDU": self.cut["heavy_naphtha"], "HCU": self.hcu["hydrocracked_heavy_naphtha"], **self.side_naphtha}
        total = sum(easy.values()) + self.coker_naphtha
        if self.refill:
            self.bought["naphtha"] = self.refill * max(0.0, min(self.normal.feed["REFORMER"], self.usual["REFORMER"]) - total)
        easy["MARKET"] = self.bought["naphtha"]
        total += self.bought["naphtha"]
        # The hydrotreater keeps up with the reformer, also where EIA lists too little of it: see doubts. It only holds the reformer back when it is out or when the user limits it.
        lost = self.case.lost.get("HDT_NAPHTHA", 0.0) if self.normal else 0.0
        room, held_at = self.usual["REFORMER"] * (1 - lost), "HDT_NAPHTHA" if lost else "REFORMER"
        if "HDT_NAPHTHA" in self.case.limited and self.limit["HDT_NAPHTHA"] < room:
            room, held_at = self.limit["HDT_NAPHTHA"], "HDT_NAPHTHA"
        if held_at == "HDT_NAPHTHA":
            self.limit["HDT_NAPHTHA"] = room
        reformed = min(total, room)
        hard = min(self.coker_naphtha, reformed)
        self.heavy_left = self.waiting[held_at] = total - reformed
        self.easy_naphtha, self.easy_left, self.hard_left = easy, sum(easy.values()) - (reformed - hard), self.coker_naphtha - hard
        self._spread(easy, (("HDT_NAPHTHA", reformed - hard),), "heavy_naphtha")
        self._send("COKER", "HDT_NAPHTHA", "heavy_naphtha", hard)
        share = hard / reformed if reformed > 0 else 0.0
        made = self._process("HDT_NAPHTHA", reformed, ("HDT_NAPHTHA", 1 - share), ("HDT_NAPHTHA_COKER", share))
        self._send("HDT_NAPHTHA", "REFORMER", "treated_naphtha", made["treated_product"])
        made = self._process("REFORMER", made["treated_product"], ("REFORMER", 1.0))
        self.reformate, self.hydrogen_made = made["reformate"], made["hydrogen"]
        self._send("REFORMER", "GASOLINE", "reformate", self.reformate)
        self._send("REFORMER", "HYDROGEN", "hydrogen", self.hydrogen_made)

    def _isomerization(self) -> None:
        """Light naphtha gains octane here. The unit runs after alkylation, so its butanes only reach the blending tank."""
        light = self.cut["light_naphtha"]
        upgraded = min(light, self.usual["ISOM"])
        self.light_left = self.waiting["ISOM"] = light - upgraded
        self._send("CDU", "ISOM", "light_naphtha", upgraded)
        made = self._process("ISOM", upgraded, ("ISOM", 1.0))
        self.isomerate = made["isomerate"]
        self._send("ISOM", "GASOLINE", "isomerate", self.isomerate)

    def _alkylation(self) -> None:
        """Alkylation joins light olefins from the catalytic cracker with isobutane. Butylenes go first."""
        v, c = self.case.value, self.case
        butylenes, propylene, room = self.fcc["butylenes"], self.fcc["propylene"], self.limit["ALKY"]
        self.alkylate = min(butylenes / v["alkylation.butylene.butylenes"], room)
        self.alkylate_propylene = min(propylene * c.share("propylene_to_alkylation") / v["alkylation.propylene.propylene"], room - self.alkylate)
        need = self.alkylate * v["alkylation.butylene.isobutane"] + self.alkylate_propylene * v["alkylation.propylene.isobutane"]
        olefins = self.alkylate * v["alkylation.butylene.butylenes"], self.alkylate_propylene * v["alkylation.propylene.propylene"]
        made = self.alkylate + self.alkylate_propylene
        self.feed["ALKY"], self.gain["ALKY"] = made, made - need - sum(olefins)
        self.butylenes_left, self.propylene_left = butylenes - olefins[0], propylene - olefins[1]
        self.waiting["ALKY"] = self.butylenes_left
        self._send("FCC", "ALKY", "olefins", sum(olefins))
        self._send("FCC", "GAS", "olefins", self.butylenes_left + self.propylene_left)
        self._send("ALKY", "GASOLINE", "alkylate", made)

        bought, butane = max(v["buy.isobutane"], -self.isobutane), max(v["buy.normal_butane"], -self.butane)         # a net sale cannot be larger than what the plant makes
        self.isobutane += bought
        self.butane += butane
        short = max(0.0, need - self.isobutane)
        turned = min(short, max(0.0, self.butane) * c.share("butane_to_isobutane"))
        self.butane -= turned
        self.isobutane += short - need
        self.isobutane_need = need
        self.bought["isobutane"], self.bought["normal_butane"] = bought + short - turned, butane

    def _gasoline(self) -> None:
        """Blend all high-octane streams, then butane up to the vapor pressure limit, then naphtha while octane allows."""
        c, v = self.case, self.case.value
        natural = max(0.0, v["buy.natural_gasoline"])
        self.bought["natural_gasoline"] = natural
        self._send("HCU", "GASOLINE", "hydrocracked_light_naphtha", self.hcu["hydrocracked_light_naphtha"])
        self._send("MARKET", "GASOLINE", "natural_gasoline", natural)
        base = {"fcc_gasoline": self.fcc["fcc_gasoline"], "reformate": self.reformate, "alkylate": self.alkylate, "alkylate_propylene": self.alkylate_propylene, "isomerate": self.isomerate,
                "hydrocracked_light_naphtha": self.hcu["hydrocracked_light_naphtha"], "natural_gasoline": natural}
        volume = sum(base.values())
        octane, pressure = (sum(x * v[f"{q}.{k}"] for k, x in base.items()) for q in ("octane", "vapor_pressure"))
        least, most = v["outage_octane_min" if self.normal else "octane_min"], v["vapor_pressure_max"]
        butane_pool = max(0.0, self.butane) + self.butylenes_left
        butane = light = heavy = 0.0
        if volume > 0:
            for _ in range(200):
                now = volume + light + heavy, pressure + light * v["vapor_pressure.light_naphtha"] + heavy * v["vapor_pressure.heavy_naphtha"]
                new_butane = min(butane_pool, _room(most * now[0] - now[1], v["vapor_pressure.normal_butane"] - most))
                total, points = volume + new_butane, octane + new_butane * v["octane.normal_butane"]
                new_light = min(self.light_left, _room(points - total * least, least - v["octane.light_naphtha"]))
                total, points = total + new_light, points + new_light * v["octane.light_naphtha"]
                new_heavy = min(self.heavy_left, _room(points - total * least, least - v["octane.heavy_naphtha"]))
                done = abs(new_butane - butane) + abs(new_light - light) + abs(new_heavy - heavy) < 1e-9
                butane, light, heavy = new_butane, new_light, new_heavy
                if done:
                    break
        self.butane_blended, self.butane_left = butane, butane_pool - butane
        if self.normal:                     # buy less before selling what is left over
            less = min(max(0.0, self.bought["isobutane"]), max(0.0, self.isobutane - self.normal.isobutane))
            self.isobutane, self.bought["isobutane"] = self.isobutane - less, self.bought["isobutane"] - less
            less = min(max(0.0, self.bought["normal_butane"]), max(0.0, self.butane_left - self.normal.butane_left))
            self.butane_left, self.bought["normal_butane"] = self.butane_left - less, self.bought["normal_butane"] - less

        self._send("CDU", "GASOLINE", "light_naphtha", light)
        self._send("CDU", "PETCHEM_NAPHTHA", "light_naphtha", self.light_left - light)
        part = heavy / self.heavy_left if self.heavy_left > 0 else 0.0
        for target, portion in (("GASOLINE", part), ("PETCHEM_NAPHTHA", 1 - part)):
            self._spread(self.easy_naphtha, ((target, self.easy_left * portion),), "heavy_naphtha")
            self._send("COKER", target, "heavy_naphtha", self.hard_left * portion)
        total = volume + butane + light + heavy
        self.octane = (octane + butane * v["octane.normal_butane"] + light * v["octane.light_naphtha"] + heavy * v["octane.heavy_naphtha"]) / total if total > 0 else None
        self.vapor_pressure = (pressure + butane * v["vapor_pressure.normal_butane"] + light * v["vapor_pressure.light_naphtha"] + heavy * v["vapor_pressure.heavy_naphtha"]) / total if total > 0 else None
        self.butane_pct = 100 * butane / total if total > 0 else None

    def _jet_and_diesel(self) -> None:
        """Split kerosene and diesel between the two products. Jet takes untreated kerosene first, then treated kerosene, then the light end of diesel."""
        cracked_kerosene, cracked_diesel = self.hcu["hydrocracked_kerosene"], self.hcu["hydrocracked_diesel"]
        clean = self.treated_kerosene + cracked_kerosene
        pool = self.raw_kerosene + clean + self.treated_diesel + cracked_diesel + self.high_sulfur
        jet = min(self.case.share("jet_share") * pool, self.raw_kerosene + clean + self.light_diesel)
        raw = min(jet, self.raw_kerosene)
        kerosene = min(jet - raw, clean)
        part = kerosene / clean if clean > 0 else 0.0
        diesel = jet - raw - kerosene
        for target, untreated, portion, moved in (("JET", raw, part, diesel), ("DISTILLATE", self.raw_kerosene - raw, 1 - part, self.treated_diesel - diesel)):
            self._send("CDU", target, "kerosene", untreated)
            self._send("HDT_KERO", target, "kerosene", self.treated_kerosene * portion)
            self._send("HCU", target, "kerosene", cracked_kerosene * portion)
            self._send("HDT_DIESEL", target, "distillate", moved)
        self._send("HCU", "DISTILLATE", "distillate", cracked_diesel)
        # Kerosene that is neither treated nor jet can use what is left of the diesel hydrotreater.
        spare = self.raw_kerosene - raw
        self.high_sulfur += spare - min(spare, self.spare_treating)

    def _gas_plant(self) -> None:
        """Propane is for sale. Isobutane goes to alkylation and butane to gasoline. The rest is for sale."""
        self._send("MARKET", "GAS", "isobutane", max(0.0, self.bought["isobutane"]))
        self._send("MARKET", "GAS", "normal_butane", max(0.0, self.bought["normal_butane"]))
        self._send("GAS", "ALKY", "isobutane", self.isobutane_need)
        self._send("GAS", "GASOLINE", "normal_butane", self.butane_blended)
        sold = max(0.0, -self.bought["isobutane"]) + max(0.0, -self.bought["normal_butane"])
        self._send("GAS", "LPG", "light_ends", self.propane + self.propylene_left + self.isobutane + self.butane_left + sold)
        for f in ("isobutane", "normal_butane"):
            self.bought[f] = max(0.0, self.bought[f])

    def _hydrogen_system(self) -> None:
        used = sum(self.hydrogen.values())
        self.bought["hydrogen"] = max(0.0, used - self.hydrogen_made)
        self._send("MARKET", "HYDROGEN", "hydrogen", self.bought["hydrogen"])
        for u in ("HCU", "HDT_GASOIL", "HDT_DIESEL", "HDT_KERO", "HDT_NAPHTHA", "ISOM"):
            self._send("HYDROGEN", u, "hydrogen", self.hydrogen[u])
        self._send("HYDROGEN", "FUEL", "hydrogen", max(0.0, self.hydrogen_made - used))

    def into(self, node: str) -> float:
        return sum(x for (_, target, _), x in self.moves.items() if target == node)


# ---------------------------------------------------------------------------
# Running a plant
# ---------------------------------------------------------------------------
def _checked(plant: Plant, settings: Settings) -> None:
    if settings.utilization is not None and not 0 < settings.utilization <= 1.2:
        raise ValueError("Utilization must be above 0% and at most 120%.")
    for unit, share in settings.availability.items():
        if unit not in UNITS:
            raise ValueError(f"The process model has no unit called {unit}. Choose from {', '.join(UNITS)}.")
        if not 0 <= share <= 1:
            raise ValueError(f"The share of the {UNITS[unit].lower()} that still runs must be between 0% and 100%.")


#: A unit cannot work without these: the olefins in a barrel of alkylate, and what the gasoil hydrotreater gives back.
_ABOVE_ZERO = ("alkylation.butylene.butylenes", "alkylation.propylene.propylene", "yield.HDT_GASOIL.treated_product")


def _case(plant: Plant, settings: Settings) -> tuple[_Case, float, tuple[str, ...]]:
    """Everything a pass needs, the crude rate in kb/d, and the user's values that lie outside the published range."""
    given, table = settings.overrides, _table(plant, settings.crude, settings.overrides)
    known = table.known
    unknown = [k for k in given if k not in known]
    if unknown:
        raise ValueError(f"The process model has no setting called {unknown[0]}. Ask for /api/refining/parameters to see them all.")
    bad = [k for k, x in given.items() if not -1e6 < x < 1e6 or (x < 0 and not k.startswith(("buy.", "gain.")))]
    if bad:
        raise ValueError(f"{known[bad[0]].name}: this value must not be negative.")
    over = [k for k, x in given.items() if known[k].unit.startswith("%") and x > 100 and not k.startswith(("yield.", "gain."))]
    if over:
        raise ValueError(f"{known[over[0]].name}: this value cannot be above 100%.")
    zero = [k for k in _ABOVE_ZERO if k in given and not given[k] > 1e-6]
    if zero:
        raise ValueError(f"{known[zero[0]].name}: this value must be above zero.")
    if abs(given.get("gain.extra", 0.0)) > 20:
        raise ValueError("The extra volume gain or loss must be between -20% and 20% of crude.")
    value = {**table.value, **{k: float(x) for k, x in given.items()}}

    # A changed cut or yield moves the others, so that the total stays the same.
    if given:
        _settle(value, given, table.groups["cut."], 100.0, "crude cuts")
        _settle(value, given, table.groups["lpg."], 100.0, "parts of the propane and butane cut")
        for r, (unit, _, tail) in RECIPES.items():
            _settle(value, given, table.groups[f"yield.{r}."], 100 + value[f"gain.{r}"], f"yields of the {UNITS[unit].lower()}{tail}")
    yields = {r: {k.rsplit(".", 1)[1]: value[k] / 100 for k in table.groups[f"yield.{r}."]} for r in RECIPES}

    stream = plant.stream_kbd
    usual_crude = stream * value["load.CDU"] / 100
    crude = settings.utilization * plant.calendar_kbd if settings.utilization is not None else usual_crude
    held_back = 0.0
    if "most.CDU" in given:                 # the user's own limit on the crude unit also holds crude back
        wanted, crude = crude, min(crude, stream * value["most.CDU"] / 100)
        held_back = 100 * (wanted - crude) / crude if crude > 0 else 0.0
    if not (stream > 0 and usual_crude > 0 and crude > 0):
        raise ValueError(f"{plant.name} has no crude to run. Check its capacity and the usual load of the crude unit.")
    capacity = {u: 100 * plant.capacity[u] / crude for u in UNITS}
    # The other units speed up and slow down with the crude unit, until they reach the highest load that they can hold.
    usual = {u: 100 * plant.capacity[u] * value[f"load.{u}"] / 100 / usual_crude for u in UNITS}
    limited = frozenset(u for u in UNITS if f"most.{u}" in given)
    most = {u: capacity[u] * (value[f"most.{u}"] if u in limited else max(value[f"most.{u}"], value[f"load.{u}"])) / 100 for u in UNITS}
    usual = {u: min(usual[u], most[u]) for u in UNITS}
    lost = {u: 1 - s for u, s in settings.availability.items() if s < 1 and plant.capacity[u] > 0}
    asphalt = 100 * plant.asphalt_kbd * value["asphalt_load"] / 100 / usual_crude
    return _Case(value, yields, capacity, usual, most, asphalt, lost, limited, held_back), crude, tuple(k for k, x in given.items() if _is_outside(known[k], x, value))


def _is_outside(p: Parameter, x: float, value: Mapping[str, float]) -> bool:
    """Does a user's value lie outside the published range? A usual load may rise to the highest load that the unit can hold, and a user may hold a unit back as far as he likes."""
    high = max(p.high, value[f"most.{p.process}"]) if p.id.startswith("load.") and p.high is not None else p.high
    low = None if p.id.startswith("most.") else p.low
    return low is not None and x < low - 1e-9 or high is not None and x > high + 1e-9


def _settle(value: dict[str, float], given: Mapping[str, float], parts: tuple[str, ...], total: float, what: str) -> None:
    """Scale the parts that the user did not set, so that all parts add up to ``total``."""
    fixed = [k for k in parts if k in given]
    if not fixed and abs(sum(value[k] for k in parts) - total) < 1e-9:
        return
    rest, room = sum(value[k] for k in parts if k not in given), total - sum(value[k] for k in fixed)
    if len(fixed) == len(parts) or rest <= 0:
        if abs(room) > 0.05:
            raise ValueError(f"The {what} must add up to {total:.1f}%. Yours add up to {total - room:.1f}%.")
        return
    if room < 0:
        raise ValueError(f"The {what} that you set add up to {total - room:.1f}%. They cannot be more than {total:.1f}%.")
    for k in parts:
        if k not in given:
            value[k] *= room / rest


def run(plant: Plant, settings: Settings = Settings()) -> Result:
    """Run a plant and return every flow in kb/d."""
    _checked(plant, settings)
    case, crude, outside = _case(plant, settings)
    done = _Pass(case)
    if case.lost:
        done = _Pass(case, done)
    k = crude / 100
    streams = [Stream(*key, volume * k if abs(volume) > 1e-12 else 0.0) for key, volume in done.moves.items()]
    units = [UnitRun(u, done.feed[u] * k, plant.capacity[u], plant.capacity[u] * (1 - case.lost.get(u, 0.0)), (done.usual if u in ("REFORMER", "ISOM") else done.limit)[u] * k, max(0.0, done.waiting[u]) * k, done.gain[u] * k) for u in UNITS]
    products = {p: done.into(p) * k for p in PRODUCTS}
    purchased = {f: x * k for f, x in done.bought.items()}
    balance = Balance(done.crude * k, sum(purchased.values()), sum(done.gain.values()) * k, sum(products.values()), done.into("FUEL") * k)
    return Result(plant, settings, crude / plant.calendar_kbd, products, streams, units, balance, purchased, done.high_sulfur * k, done.octane, done.vapor_pressure, done.butane_pct, outside, {c: case.value[f"cut.{c}"] for c in CUTS})


class _Job:
    """A plant and its settings as the key of a cache."""

    def __init__(self, plant: Plant, settings: Settings):
        self.plant, self.settings = plant, settings
        self.key = (library().stamp, plant.kind, plant.id, plant.region, plant.padd, plant.calendar_kbd, plant.asphalt_kbd, plant.hydrocracker_distillate_pct, plant.crude_mix, tuple(plant.capacity.values()),
                    settings.utilization, settings.crude, tuple(sorted(settings.availability.items())), tuple(sorted(settings.overrides.items())))

    def __hash__(self) -> int:
        return hash(self.key)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _Job) and self.key == other.key


@lru_cache(maxsize=128)
def _remembered(job: _Job) -> Result:
    return run(job.plant, job.settings)


def rerun(plant: Plant, settings: Settings) -> Result:
    """``run`` with a memory. A user who changes one price needs the same dozen runs again."""
    return _remembered(_Job(plant, settings))


@dataclass(frozen=True)
class Explained:
    """The change of each product between two runs, in kb/d, split by cause. The three parts add up to the change."""

    settings: dict[str, float]          # utilization, crude and process settings
    unit: dict[str, float]              # the units that are out, with crude runs unchanged
    crude: dict[str, float]             # the crude that the plant does not run because of the outage


def explain(before: Result, after: Result) -> Explained:
    """Split the change between two runs of one plant into the user's settings, the lost units and the crude cut that follows."""
    plant, s = after.plant, after.settings
    if not any(x < 1 and plant.capacity[u] > 0 for u, x in s.availability.items()):
        nothing = dict.fromkeys(PRODUCTS, 0.0)
        return Explained({p: after.products[p] - before.products[p] for p in PRODUCTS}, nothing, dict(nothing))
    whole = run(plant, Settings(s.utilization, s.crude, {}, s.overrides))
    no_cut = {f"crude_cut.{u}": 0.0 for u in UNITS if u != "CDU"}
    same_crude = run(plant, Settings(s.utilization, s.crude, {u: x for u, x in s.availability.items() if u != "CDU"}, {**s.overrides, **no_cut}))
    return Explained(
        {p: whole.products[p] - before.products[p] for p in PRODUCTS}, {p: same_crude.products[p] - whole.products[p] for p in PRODUCTS}, {p: after.products[p] - same_crude.products[p] for p in PRODUCTS})


def total_feed(result: Result) -> float:
    """Crude plus bought oil, the basis on which companies report yields and operating cost. Hydrogen does not count."""
    return result.balance.feed + sum(x for f, x in result.purchased.items() if f != "hydrogen")


def setting(result: Result, id: str) -> float:
    """The value of one setting in a run: the user's own, or the usual one."""
    s = result.settings
    return float(s.overrides[id]) if id in s.overrides else _table(result.plant, s.crude, s.overrides).value[id]


@dataclass(frozen=True)
class Limit:
    """Something that stops the plant from making more, with the volume that finds no room."""

    id: str                             # unit, or octane | vapor_pressure | jet
    kbd: float | None
    text: str


#: What happens to the oil that finds no room in a unit.
_NO_ROOM = {
    "CDU": "of crude is not run", "VDU": "of residue goes to fuel oil", "COKER": "of residue goes to fuel oil", "HDT_GASOIL": "of gasoil goes to the catalytic cracker untreated", "FCC": "of gasoil is for sale unfinished",
    "HCU": "of gasoil is for sale unfinished", "HDT_NAPHTHA": "of naphtha is not reformed", "REFORMER": "of naphtha is not reformed", "ISOM": "of light naphtha is not upgraded", "ALKY": "of butylenes is not made into alkylate",
    "HDT_KERO": "of kerosene stays untreated", "HDT_DIESEL": "of diesel stays high in sulfur",
}
AT_USUAL_LOAD = ("REFORMER", "ISOM")        # the model does not push these two above their usual load


def limits(result: Result) -> tuple[Limit, ...]:
    """Every limit that binds in a run: units first, then the quality of gasoline and the oil that can become jet.

    Most kerosene needs no treating, and untreated gasoil can still be cracked. So these two hydrotreaters only count when they leave
    high-sulfur oil behind or when the user limits them.
    """
    s, plant, feed, out = result.settings, result.plant, result.balance.feed, []
    kbd = lambda x: f"{x:,.0f} thousand b/d" if x >= 10 else f"{x:.1f} thousand b/d"
    value = lambda k: setting(result, k)
    touched = {u for u in UNITS if f"most.{u}" in s.overrides or (s.availability.get(u, 1) < 1 and plant.capacity[u] > 0)}
    for u in result.units:
        if not u.bottleneck or (u.id == "HDT_GASOIL" and u.id not in touched) or (u.id == "HDT_KERO" and u.id not in touched and result.high_sulfur < 0.001 * feed):
            continue
        if u.overloaded:
            out.append(Limit("CDU", None, f"Crude unit: at {u.load:.1f}% of its stream-day capacity. The model takes {100 * u.limit / u.capacity:.1f}% as the most that it can hold over time."))
            continue
        held = u.id not in touched and u.limit < 0.99 * u.capacity * max(value(f"most.{u.id}"), value(f"load.{u.id}")) / 100       # in an outage, the others may only take a part of the load
        state = ("out" if u.charge < 0.05 else f"at your limit of {kbd(u.charge)}" if f"most.{u.id}" in s.overrides else f"at its usual load of {u.load:.0f}%" if u.id in AT_USUAL_LOAD
                 else f"at {kbd(u.charge)}, the most that the model gives it during an outage" if held else f"full at {kbd(u.charge)}")
        same = u.id == "HCU" and any(x.id == "FCC" for x in out)          # both take the same gasoil
        out.append(Limit(u.id, u.waiting, f"{u.name}: {state}." + ("" if same else f" {kbd(u.waiting)} {_NO_ROOM[u.id]}.")))
    least = value("outage_octane_min") if any(s.availability.get(u, 1) < 1 for u in touched) else value("octane_min")
    naphtha, gas = result.products["PETCHEM_NAPHTHA"], result.products["LPG"]
    if result.octane is not None and result.octane < least - 0.005:
        out.append(Limit("octane", naphtha if naphtha > 0.001 * feed else None, f"Octane of gasoline: {result.octane:.1f}, below the lowest allowed value of {least:.1f}. The plant would have to buy high-octane parts, or sell part of this gasoline as a blending component."))
    elif result.octane is not None and result.octane <= least + 0.005 and naphtha > 0.001 * feed:
        out.append(Limit("octane", naphtha, f"Octane of gasoline: at its lowest allowed value, {least:.1f}. {kbd(naphtha)} of naphtha stays out of gasoline."))
    if result.vapor_pressure is not None and result.vapor_pressure >= value("vapor_pressure_max") - 0.005 and gas > 0.001 * feed:
        out.append(Limit("vapor_pressure", None, f"Vapor pressure of gasoline: at its highest allowed value, {value('vapor_pressure_max'):.1f} psi. No more butane can go in."))
    jet, pool = result.products["JET"], result.products["JET"] + result.products["DISTILLATE"]
    if pool > 0 and 100 * jet / pool < value("jet_share") - 0.05:
        out.append(Limit("jet", None, f"Jet fuel: all oil that can become jet is in use. The plant makes {100 * jet / pool:.0f}% jet, and {value('jet_share'):.0f}% was asked for."))
    return tuple(out)


def cut_range(result: Result) -> tuple[dict[str, float], dict[str, float]] | None:
    """What an outage changes if the plant cuts the least crude that the process file thinks possible, and if it cuts the most. kb/d by product. None if the user set the cuts, or if only the crude unit is out."""
    plant, s = result.plant, result.settings
    known = _table(plant, s.crude, s.overrides).known
    cuts = {k: known[k] for u in UNITS if s.availability.get(u, 1) < 1 and plant.capacity[u] > 0 and (k := f"crude_cut.{u}") in known and k not in s.overrides}
    if not any(p.low is not None and p.high is not None and p.low < p.high for p in cuts.values()):
        return None
    whole = run(plant, Settings(s.utilization, s.crude, {}, s.overrides)).products
    least, most = (run(plant, replace(s, overrides={**s.overrides, **{k: getattr(p, end) for k, p in cuts.items()}})).products for end in ("low", "high"))
    return {p: least[p] - whole[p] for p in PRODUCTS}, {p: most[p] - whole[p] for p in PRODUCTS}


def outage_notes(result: Result) -> tuple[str, ...]:
    """What the model assumes about the units that are out: how much crude the plant cuts, and what it buys."""
    s, plant, known = result.settings, result.plant, _table(result.plant, result.settings.crude, result.settings.overrides).known
    out, rows = [u for u in UNITS if s.availability.get(u, 1) < 1 and plant.capacity[u] > 0], []
    number = lambda x: f"{x:.2f}".rstrip("0").rstrip(".")

    def cut(u: str) -> str:
        p, now = known[f"crude_cut.{u}"], setting(result, f"crude_cut.{u}")
        return f"{number(now)} barrel{'' if now == 1 else 's'} for each barrel of {'product' if u in PRODUCT_BASIS else 'feed'} that the {UNITS[u].lower()} loses" + (f" (it could be {number(p.low)} to {number(p.high)})" if p.low is not None and p.high is not None else "")

    if units := [u for u in out if u != "CDU"]:
        rows.append(f"When a unit stops, its feed has no home, so the plant also cuts crude. How much it cuts is an assumption: {listed([cut(u) for u in units])}. The table shows that effect on its own line.")
    if ends := cut_range(result):
        kbd = lambda x: f"{max(0.0, -x):,.0f}" if x <= -100 else f"{max(0.0, -x):.1f}"
        lost = lambda x: f"{kbd(x['GASOLINE'])} of gasoline and {kbd(x['DISTILLATE'] + x['JET'])} of diesel and jet"
        rows.append(f"This assumption decides much of the loss of diesel and jet. With the lowest cut, the outage takes {lost(ends[0])}, in thousand b/d. With the highest, it takes {lost(ends[1])}.")
    share = setting(result, "outage_purchases")
    if share > 0 and {"CDU", "VDU"} & set(out):
        first = [f"the {UNITS[u].lower()}" for u in ("CDU", "VDU") if u in out]
        rows.append(f"The model assumes that the plant buys {number(share)}% of the feed that the other units lose when {listed(first)} {'slow down or stop' if len(first) > 1 else 'slows down or stops'}." + (" A whole region could hardly buy that much, so the real loss would be larger." if plant.kind == "region" else " You can change that share."))
    return tuple(rows)


def listed(parts: list[str]) -> str:
    """Like "a, b and c"."""
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def other_oil(repo: Repo, region: str) -> float | None:
    """How much of the oil that goes through the crude units of a PADD or the US is not crude, in percent, over the last 52 weeks. None for a district, because EIA has no weekly figure for it.

    EIA's utilization counts gross inputs, and they also hold other oil, such as unfinished oil."""
    whole, crude = (repo.get(f"W.{c}.CRUDE.{region}").tail(52) for c in ("gross_inputs", "refinery_inputs"))
    weeks = whole.index.intersection(crude.index)
    return float(100 * (1 - crude[weeks].sum() / whole[weeks].sum())) if len(weeks) >= 26 and whole[weeks].sum() > 0 else None


def doubts(normal: Result) -> tuple[str, ...]:
    """Signs that the model fits this plant badly, in plain words. Judge the run without an outage, because an outage shifts these shares by design."""
    plant, feed, out = normal.plant, normal.balance.feed, []
    share = lambda volume: 100 * volume / feed if feed > 0 else 0.0
    if plant.kind != "type":
        for text in library().raw["blending"]["reference_check"]["warnings"]:
            if text.startswith(plant.region) and plant.region.startswith("RD_"):
                out.append("Check against EIA's yields of 2025. " + re.sub(r"^RD_\w+ \((.+?)\)", r"The \1 district", text))
    if plant.kind != "refinery":
        return tuple(out)
    if plant.idle_kbd >= plant.calendar_kbd > 0:
        out.append(f"EIA listed all crude capacity of this site as idle on {plant.capacity_date:%d %B %Y}. The run shows what the units could do, not what they do.".replace(" 0", " "))
    for name, kbd in plant.left_out:
        out.append(f"EIA lists a {name} of {kbd:.0f} thousand b/d here. The model leaves it out, so its split of the residue can be wrong.")
    treater = normal.unit("HDT_NAPHTHA")
    if treater.charge > 1.05 * treater.capacity:
        listed = f"The model sends {treater.charge:.0f} thousand b/d to the naphtha hydrotreater, and EIA lists a capacity of {treater.capacity:.0f} here." if treater.capacity > 0 else "EIA lists a reformer here, but no naphtha hydrotreater."
        out.append(f"{listed} The site probably treats naphtha in another unit too, so the model does not hold the reformer back.")
    if (x := share(normal.products["RESID"])) > 10:
        out.append(f"The model leaves {x:.0f}% of the crude as residual fuel oil. Few US refineries sell that much. The real site may sell part of it as feed for another refinery, or run a lighter crude.")
    if (x := share(normal.purchased["heavy_gasoils"])) > 10:
        out.append(f"The model buys gasoil equal to {x:.0f}% of the crude to fill the crackers. The real site may run a different crude, or run these units less full.")
    if (x := share(normal.products["PETCHEM_NAPHTHA"])) > 12:
        out.append(f"The model leaves {x:.0f}% of the crude as naphtha for sale, because EIA lists little or no reforming capacity here. The real site may blend it into gasoline with bought parts.")
    if (x := share(normal.products["GASOIL_SALES"])) > 10:
        out.append(f"The model leaves {x:.0f}% of the crude as gasoil for sale, because EIA lists little or no cracking capacity here.")
    return tuple(out)
