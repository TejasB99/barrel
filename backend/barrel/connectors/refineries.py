"""Every US refinery and its process units, from EIA's Refinery Capacity Report.

EIA publishes one workbook a year, in June. It gives the capacity of each plant on
1 January, from a survey that every refinery must answer (Form EIA-820).

The ``refineries`` table
    One row for each plant in the report, idle plants included. Capacities are REPORTED.

    name                        A short label for maps and lists: the usual brand and the town, or the plant's own name.
    operator, parent            As EIA lists them on ``capacity_date``. A plant sold since then still shows its old owner.
    operating_classification    EIA's label on ``capacity_date``: ``operating``, ``partly idle`` or ``idle``.
                                It says nothing about today. Current status is unknown unless a public report gives it.
    cdu_operable_bcd            Crude distillation capacity, operating plus idle, in barrels per calendar day.
    cdu_bsd                     The same in barrels per stream day: the rate on a day when the unit runs.
    padd_share, us_share        DERIVED. Share of operable calendar-day capacity, from 0 to 1.
    complexity_index            ESTIMATED. See ``complexity`` below and ``nelson_factors.json``.
    complexity_unscored         Units of this plant for which no factor is published, so the index leaves them out.
    has_fcc, fcc_bsd and so on  Whether the plant has the unit, and its capacity in barrels per stream day.
                                Hydrogen is in MMcf/d and sulfur in short tons per day.
    released                    The day EIA published the report. Use it for point-in-time views.

    A zero is a reported zero. The workbook lists only the units that a plant has, and EIA's
    printed tables 3 and 4 show 0 for the others. Since 2024 the report also covers plants that
    run refinery units but distil no crude oil, such as Excel Paralubes. EIA includes them in its
    count of refineries. Their crude capacity is 0.

The ``refinery_units`` table
    One row for each plant, unit, unit of measure and year.

    source_label    EIA's own words. Some units have two or three lines: high and low pressure reforming are both ``REFORMER``.
    basis           ``charge`` is what a unit takes in. ``production`` is what it makes.
    unit            ``b/cd``, ``b/sd``, ``MMcf/d`` or ``st/d``. Never add rows with different units.
    year_basis      ``current`` is capacity on 1 January. ``next`` is what the refiner expects a year later.

    Calendar-day and stream-day rows describe the same equipment. EIA gives both only for
    crude distillation, coking, catalytic cracking, hydrocracking and reforming.
    ``FCC_RECYCLE`` is feed that goes through the FCC a second time, so never add it to ``FCC``.
    The report has no storage capacity.

Where the plants are
    The report gives a town, not a position. ``refinery_locations.csv`` holds a position with its
    evidence for each plant. When EIA adds or renames a plant, this stage stops and keeps the
    previous tables until someone runs ``tools/match_refineries.py`` and adds the plant.
"""

from __future__ import annotations

import io
import json
from dataclasses import dataclass
from datetime import date
from functools import partial
from itertools import islice
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from ..core.taxonomy import PADDS, REFINING_DISTRICTS, REGIONS, STATE_TO_PADD
from ..store.raw import NotPublished, RawFile, RawStore, SourceUnavailable
from . import eia_bulk

if TYPE_CHECKING:
    from ..ingest.build import IngestContext

SOURCE = "eia_refcap"
REPORT_PAGE = "https://www.eia.gov/petroleum/refinerycapacity/"
SURVEY = 820
FIRST_REPORT = 2026              # the location list starts with this report
RELEASE_MONTH = 6
RELEASED = {2026: date(2026, 6, 26)}   # from EIA's report page

LOCATIONS, PARENTS, FACTORS = "refinery_locations.csv", "refinery_parents.csv", "nelson_factors.json"
PLANT = ["company", "site", "state"]   # identifies a plant in the report


# ---------------------------------------------------------------------------
# EIA's words and ours
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Unit:
    name: str
    group: str


UNITS: dict[str, Unit] = {
    "CDU": Unit("Atmospheric crude distillation", "distillation"),
    "VDU": Unit("Vacuum distillation", "distillation"),
    "FCC": Unit("Catalytic cracking, fresh feed", "conversion"),
    "FCC_RECYCLE": Unit("Catalytic cracking, recycled feed", "conversion"),
    "HCU": Unit("Hydrocracking", "conversion"),
    "COKER": Unit("Coking", "conversion"),
    "VISBREAKER": Unit("Visbreaking", "conversion"),
    "THERMAL_OTHER": Unit("Other thermal cracking", "conversion"),
    "SDA": Unit("Solvent deasphalting", "separation"),
    "REFORMER": Unit("Catalytic reforming", "octane"),
    "ALKY": Unit("Alkylation", "octane"),
    "ISOM": Unit("Pentane and hexane isomerization", "octane"),
    "ISOM_C4": Unit("Butane isomerization", "octane"),
    "HDT_NAPHTHA": Unit("Naphtha and reformer feed hydrotreating", "hydrotreating"),
    "HDT_GASOLINE": Unit("Gasoline desulfurization", "hydrotreating"),
    "HDT_KEROSENE": Unit("Kerosene and jet hydrotreating", "hydrotreating"),
    "HDT_DISTILLATE": Unit("Diesel and other distillate hydrotreating", "hydrotreating"),
    "HDT_GASOIL": Unit("Heavy gas oil hydrotreating", "hydrotreating"),
    "HDT_RESID": Unit("Residual oil desulfurization", "hydrotreating"),
    "HDT_OTHER": Unit("Other desulfurization", "hydrotreating"),
    "AROMATICS": Unit("Aromatics", "products"),
    "ASPHALT": Unit("Asphalt and road oil", "products"),
    "LUBES": Unit("Lubricants", "products"),
    "PETCOKE": Unit("Marketable petroleum coke", "products"),
    "HYDROGEN": Unit("Hydrogen production", "utilities"),
    "SULFUR": Unit("Sulfur recovery", "utilities"),
}

#: PRODUCT in the workbook -> our unit, and EIA's code for the same line in its published series.
#: Operating and idle capacity are parts of operable capacity, so they are not units of their own.
#: EIA's printed table 4 also has isooctane, but its published total is 0: no US refinery reports any.
LABELS: dict[str, tuple[str, str]] = {
    "TOTAL OPERABLE CAPACITY": ("CDU", "8D0"),
    "TOTAL OPER CAP (PROJECTED, NEXT YEAR)": ("CDU", ""),
    "OPERATING CAPACITY": ("CDU_OPERATING", "8DO"),
    "IDLE CAPACITY": ("CDU_IDLE", "8DI"),
    "VACUUM DISTILLATION": ("VDU", "8CV0"),
    "THERM CRACKING, DELAYED COKING": ("COKER", "8CTCD"),
    "THERM CRACKING, FLUID COKING": ("COKER", "8CTCF"),
    "THERM CRACKING, VISBREAKING": ("VISBREAKER", "8CTV"),
    "THERM CRACKING, OTHER (INCLDNG GAS OIL)": ("THERMAL_OTHER", "8CTO"),
    "CAT CRACKING: FRESH FEED": ("FCC", "8CCF"),
    "CAT CRACKING: RECYCLED FEED": ("FCC_RECYCLE", "8CCR"),
    "CAT HYDROCRACKING, DISTILLATE": ("HCU", "8CHD"),
    "CAT HYDROCRACKING, GAS OIL": ("HCU", "8CHG"),
    "CAT HYDROCRACKING, RESIDUAL": ("HCU", "8CHR"),
    "CAT REFORMING: HIGH PRESSURE": ("REFORMER", "8CRH"),
    "CAT REFORMING: LOW PRESSURE": ("REFORMER", "8CRL"),
    "DESULFURIZATION, NAPHTHA/REFORMER FEED": ("HDT_NAPHTHA", "8CDHN"),
    "DESULFURIZATION, GASOLINE": ("HDT_GASOLINE", "8CDDG"),
    "DESULFURIZATION, KEROSENE AND JET": ("HDT_KEROSENE", "8CDHDJ"),
    "DESULFURIZATION, DIESEL FUEL": ("HDT_DISTILLATE", "8CDHDD"),
    "DESULFURIZATION, OTHER DISTILLATE": ("HDT_DISTILLATE", "8CDHDO"),
    "DESULFURIZATION, HEAVY GAS OIL": ("HDT_GASOIL", "8CDHH"),
    "DESULFURIZATION, RESIDUAL": ("HDT_RESID", "8CDHOR"),
    "DESULFURIZATION, OTHER": ("HDT_OTHER", "8CDHOO"),
    "FUELS SOLVENT DEASPHALTING": ("SDA", "8CF0"),
    "ALKYLATES": ("ALKY", "8PA"),
    "AROMATICS": ("AROMATICS", "8PR"),
    "ASPHALT & ROAD OIL": ("ASPHALT", "8PP"),
    "ISOMERIZATION (ISOBUTANE)": ("ISOM_C4", "8PIB"),
    "ISOMERIZATION (ISOPENTANE/ISOHEXANE)": ("ISOM", "8PIP"),
    "LUBRICANTS": ("LUBES", "8PL"),
    "PETCOKE,MARKET": ("PETCOKE", "8PM"),
    "HYDROGEN (MMCFD)": ("HYDROGEN", "8PH"),
    "SULFUR (SHORT TONS/DAY)": ("SULFUR", "8PS"),
}
NEXT_YEAR_CRUDE = "TOTAL OPER CAP (PROJECTED, NEXT YEAR)"   # the only label that carries its year itself
OWN_UNIT = {"HYDROGEN": "MMcf/d", "SULFUR": "st/d"}         # every other quantity is in barrels per day

#: SUPPLY in the workbook -> basis, unit of measure and year.
SUPPLY: dict[str, tuple[str, str, str]] = {
    "Atmospheric Crude Distillation Capacity (barrels per calendar day)": ("charge", "b/cd", "current"),
    "Atmospheric Crude Distillation Capacity (barrels per stream day)": ("charge", "b/sd", "current"),
    "Downstream Charge Capacity, Current Year (barrels per calendar day)": ("charge", "b/cd", "current"),
    "Downstream Charge Capacity, Current Year (barrels per stream day)": ("charge", "b/sd", "current"),
    "Downstream Charge Capacity, Next Year (barrels per stream day)": ("charge", "b/sd", "next"),
    "Production Capacity, Current Year (barrels per stream day except sulfur and hydrogen)": ("production", "b/sd", "current"),
    "Production Capacity, Next Year (barrels per stream day except sulfur and hydrogen)": ("production", "b/sd", "next"),
}

#: RDIST_LABEL -> our region. PADD 4 and PADD 5 are one refining district each.
DISTRICTS: dict[str, str] = {
    "East Coast": "RD_EC", "Appalachian No. 1": "RD_AP",
    "Indiana-Illinois-Kentucky": "RD_2A", "Minnesota-Wisconsin-North and South Dakota": "RD_2B", "Oklahoma-Kansas-Missouri": "RD_2C",
    "Texas Inland": "RD_3A", "Texas Gulf Coast": "RD_3B", "Louisiana Gulf Coast": "RD_3C", "North Louisiana-Arkansas": "RD_3D", "New Mexico": "RD_3E",
    "Rocky Mountain": "P4", "West Coast": "P5",
}

#: Columns of ``refineries`` that make filtering easy: ``has_<name>`` and the capacity in the unit of measure given.
SUMMARY: dict[str, tuple[str, tuple[str, ...]]] = {
    "vacuum": ("bsd", ("VDU",)),
    "fcc": ("bsd", ("FCC",)),
    "hydrocracker": ("bsd", ("HCU",)),
    "coker": ("bsd", ("COKER",)),
    "visbreaker": ("bsd", ("VISBREAKER",)),
    "deasphalting": ("bsd", ("SDA",)),
    "reformer": ("bsd", ("REFORMER",)),
    "alkylation": ("bsd", ("ALKY",)),
    "isomerization": ("bsd", ("ISOM", "ISOM_C4")),
    "hydrotreater": ("bsd", tuple(u for u in UNITS if u.startswith("HDT_"))),
    "aromatics": ("bsd", ("AROMATICS",)),
    "asphalt": ("bsd", ("ASPHALT",)),
    "lubricants": ("bsd", ("LUBES",)),
    "hydrogen": ("mmcfd", ("HYDROGEN",)),
    "sulfur": ("std", ("SULFUR",)),
}
COLUMN_UNIT = {"bsd": "b/sd", "mmcfd": "MMcf/d", "std": "st/d"}

#: State name -> postal code and bounding box (west, south, east, north).
#: From the Census Bureau's 2021 county boundaries, rounded outwards. Alaska's box stops at 180 degrees.
STATES: dict[str, tuple[str, tuple[float, float, float, float]]] = {
    "Alabama": ("AL", (-88.48, 30.22, -84.88, 35.01)), "Alaska": ("AK", (-179.15, 51.21, -129.97, 71.37)),
    "Arizona": ("AZ", (-114.82, 31.33, -109.04, 37.01)), "Arkansas": ("AR", (-94.62, 33.00, -89.64, 36.50)),
    "California": ("CA", (-124.41, 32.53, -114.13, 42.01)), "Colorado": ("CO", (-109.07, 36.99, -102.04, 41.01)),
    "Connecticut": ("CT", (-73.73, 40.98, -71.78, 42.06)), "Delaware": ("DE", (-75.79, 38.45, -75.04, 39.84)),
    "District of Columbia": ("DC", (-77.12, 38.79, -76.90, 39.00)), "Florida": ("FL", (-87.64, 24.52, -80.03, 31.01)),
    "Georgia": ("GA", (-85.61, 30.35, -80.84, 35.01)), "Hawaii": ("HI", (-178.34, 18.91, -154.80, 28.41)),
    "Idaho": ("ID", (-117.25, 41.98, -111.04, 49.01)), "Illinois": ("IL", (-91.52, 36.97, -87.49, 42.51)),
    "Indiana": ("IN", (-88.10, 37.77, -84.78, 41.77)), "Iowa": ("IA", (-96.64, 40.37, -90.14, 43.51)),
    "Kansas": ("KS", (-102.06, 36.99, -94.58, 40.01)), "Kentucky": ("KY", (-89.58, 36.49, -81.96, 39.15)),
    "Louisiana": ("LA", (-94.05, 28.92, -88.81, 33.02)), "Maine": ("ME", (-71.09, 42.97, -66.94, 47.46)),
    "Maryland": ("MD", (-79.49, 37.91, -75.04, 39.73)), "Massachusetts": ("MA", (-73.51, 41.23, -69.92, 42.89)),
    "Michigan": ("MI", (-90.42, 41.69, -82.41, 48.24)), "Minnesota": ("MN", (-97.24, 43.49, -89.49, 49.39)),
    "Mississippi": ("MS", (-91.66, 30.17, -88.09, 35.00)), "Missouri": ("MO", (-95.78, 35.99, -89.09, 40.62)),
    "Montana": ("MT", (-116.05, 44.35, -104.03, 49.01)), "Nebraska": ("NE", (-104.06, 39.99, -95.30, 43.01)),
    "Nevada": ("NV", (-120.01, 35.00, -114.03, 42.01)), "New Hampshire": ("NH", (-72.56, 42.69, -70.61, 45.31)),
    "New Jersey": ("NJ", (-75.56, 38.92, -73.89, 41.36)), "New Mexico": ("NM", (-109.06, 31.33, -103.00, 37.01)),
    "New York": ("NY", (-79.77, 40.49, -71.85, 45.02)), "North Carolina": ("NC", (-84.33, 33.84, -75.46, 36.59)),
    "North Dakota": ("ND", (-104.05, 45.93, -96.55, 49.01)), "Ohio": ("OH", (-84.83, 38.40, -80.51, 41.98)),
    "Oklahoma": ("OK", (-103.01, 33.61, -94.43, 37.01)), "Oregon": ("OR", (-124.57, 41.99, -116.46, 46.30)),
    "Pennsylvania": ("PA", (-80.52, 39.71, -74.68, 42.27)), "Rhode Island": ("RI", (-71.87, 41.14, -71.12, 42.02)),
    "South Carolina": ("SC", (-83.36, 32.03, -78.54, 35.22)), "South Dakota": ("SD", (-104.06, 42.47, -96.43, 45.95)),
    "Tennessee": ("TN", (-90.32, 34.98, -81.64, 36.68)), "Texas": ("TX", (-106.65, 25.83, -93.50, 36.51)),
    "Utah": ("UT", (-114.06, 36.99, -109.04, 42.01)), "Vermont": ("VT", (-73.44, 42.72, -71.46, 45.02)),
    "Virginia": ("VA", (-83.68, 36.54, -75.24, 39.47)), "Washington": ("WA", (-124.77, 45.54, -116.91, 49.01)),
    "West Virginia": ("WV", (-82.65, 37.20, -77.71, 40.64)), "Wisconsin": ("WI", (-92.89, 42.49, -86.80, 47.09)),
    "Wyoming": ("WY", (-111.06, 40.99, -104.05, 45.01)),
}
STATE_BOXES = dict(STATES.values())
#: ``atlas`` is EIA's own map layer. ``manual`` was found by hand, with the evidence in the file. ``geocoded_city`` is only the town.
LOCATION_BASES = ("atlas", "manual", "geocoded_city")


# ---------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------
def report_years(today: date) -> range:
    """Reports to try, newest first. The new report comes out in June."""
    newest = today.year if today.month >= RELEASE_MONTH else today.year - 1
    return range(max(newest, FIRST_REPORT), FIRST_REPORT - 1, -1)


def fetch_report(raw: RawStore, today: date) -> tuple[RawFile, int]:
    """The newest report that EIA offers, and its year. From June, the new one may still be to come."""
    for year in report_years(today):
        name = f"refcap{year % 100:02d}.xlsx"
        try:
            return raw.fetch(SOURCE, name, REPORT_PAGE + name, check=partial(_check_file, year), may_be_missing=True), year
        except SourceUnavailable:       # not published yet, or no connection: use the report before it
            continue
    raise SourceUnavailable("EIA's Refinery Capacity Report could not be downloaded and no copy is on disk")


def _check_file(year: int, data: bytes) -> None:
    """Raise unless the bytes are the report for this year. A web page in its place means that EIA has no such file."""
    if data.lstrip().startswith(b"<"):
        raise NotPublished(f"EIA has no refinery report for {year}")
    import openpyxl      # 200 modules, and only a refresh reads a workbook. The map takes the names of the states from this file

    sheet = openpyxl.load_workbook(io.BytesIO(data), read_only=True).worksheets[0]
    first = dict(zip(*islice(sheet.iter_rows(values_only=True), 2)))
    found = str(first.get("SURVEY")), str(first.get("PERIOD"))          # EIA stores both as text
    if found != (str(SURVEY), f"{year % 100:02d}"):
        raise ValueError(f"expected survey {SURVEY} for {year}, found survey {found[0]} for year {found[1]}")


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------
def read_report(path: Path) -> tuple[pd.DataFrame, int]:
    """Every line of the workbook in our words, and the report year.

    Stops on anything unexpected. A label that BARREL does not know could be a new kind of
    unit or a new unit of measure, and guessing would put a wrong number on a named plant.
    """
    raw = pd.read_excel(path)
    names = {"CORPORATION": "corporation", "COMPANY_NAME": "company", "SITE": "site", "STATE_NAME": "state", "PADD": "padd",
             "RDIST_LABEL": "district", "PRODUCT": "source_label", "SUPPLY": "supply", "QUANTITY": "value"}
    missing = {*names, "SURVEY", "PERIOD"} - set(raw.columns)
    if missing:
        raise ValueError(f"the workbook has no column {', '.join(sorted(missing))}")
    if set(raw.SURVEY.astype(int)) != {SURVEY} or raw.PERIOD.nunique() != 1:
        raise ValueError(f"expected one year of survey {SURVEY}, found surveys {sorted(set(raw.SURVEY))} and years {sorted(set(raw.PERIOD))}")
    year = 2000 + int(raw.PERIOD.iloc[0])
    rows = raw[list(names)].rename(columns=names)
    if rows.isna().any(axis=None):
        raise ValueError(f"empty cells in {', '.join(rows.columns[rows.isna().any()])}")
    rows["value"] = pd.to_numeric(rows.value).astype(float)
    if (rows.value < 0).any():
        raise ValueError("negative capacity")

    supply = rows.pop("supply").str.replace("steam day", "stream day")          # a typing error in EIA's label
    _known("SUPPLY", supply, SUPPLY)
    _known("PRODUCT", rows.source_label, LABELS)
    _known("STATE_NAME", rows.state, STATES)
    _known("RDIST_LABEL", rows.district, DISTRICTS)
    rows["unit_id"] = rows.source_label.map(lambda s: LABELS[s][0])
    rows["basis"], rows["unit"], rows["year_basis"] = zip(*supply.map(SUPPLY))
    rows["unit"] = rows.unit_id.map(OWN_UNIT).fillna(rows.unit)
    rows.loc[rows.source_label == NEXT_YEAR_CRUDE, "year_basis"] = "next"
    rows["state"] = rows.state.map(lambda s: STATES[s][0])
    rows["padd"] = "P" + rows.padd.astype(str)
    rows["district"] = rows.district.map(DISTRICTS)
    _consistent(rows)
    return rows, year


def _known(column: str, found: pd.Series, known: dict) -> None:
    unknown = sorted(set(found) - set(known))
    if unknown:
        raise ValueError(f"{column} has values that BARREL does not know: {'; '.join(map(repr, unknown[:5]))}")


def _consistent(rows: pd.DataFrame) -> None:
    """Each plant must have one owner, region and district, and no line may appear twice."""
    twice = rows.duplicated([*PLANT, "source_label", "unit", "year_basis"])
    if twice.any():
        raise ValueError(f"{twice.sum()} lines appear twice, for example {_plant(rows[twice].iloc[0])}, {rows[twice].iloc[0].source_label}")
    mixed = (rows.groupby(PLANT)[["corporation", "padd", "district"]].nunique() > 1).any(axis=1)
    if mixed.any():
        raise ValueError(f"more than one owner or region for {', '.join(mixed.index[mixed][0])}")
    parent = rows.district.map(lambda d: REFINING_DISTRICTS[d].parent if d in REFINING_DISTRICTS else d)
    wrong = rows[(rows.state.map(STATE_TO_PADD) != rows.padd) | (parent != rows.padd)]
    if len(wrong):
        raise ValueError(f"PADD, state and refining district do not agree for {_plant(wrong.iloc[0])}")


def _plant(row: pd.Series) -> str:
    return f"{row.company} at {row.site}, {row.state}"


def load_locations(path: Path) -> pd.DataFrame:
    """The hand-checked list of plants, one row each, with a position inside the plant's state."""
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    needed = ["refinery_id", "name", *PLANT, "operator", "site_name", "lat", "lon", "source_publisher", "source_url", "source_record"]
    unfinished = table[(table[needed] == "").any(axis=1) | ~table.location_basis.isin(LOCATION_BASES)]
    if len(unfinished):
        raise ValueError(f"{path.name}: a position, a name or its evidence is missing for {', '.join(unfinished.refinery_id[:5])}")
    for columns in (["refinery_id"], ["name"], PLANT, ["lat", "lon"]):
        if table.duplicated(columns).any():
            raise ValueError(f"{path.name}: two rows have the same {' and '.join(columns)}: {table[table.duplicated(columns)].iloc[0].refinery_id}")
    _known("state", table.state, STATE_BOXES)
    table = table.astype({"lat": float, "lon": float})
    outside = table[~in_state(table)]
    if len(outside):
        raise ValueError(f"{path.name}: position outside the state for {', '.join(outside.refinery_id[:5])}")
    return table


def in_state(table: pd.DataFrame) -> pd.Series:
    """Whether each position falls inside its state's bounding box. Missing positions do not."""
    box = pd.DataFrame(table.state.map(STATE_BOXES).tolist(), index=table.index, columns=["west", "south", "east", "north"])
    return table.lon.between(box.west, box.east) & table.lat.between(box.south, box.north)


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------
def build_tables(rows: pd.DataFrame, year: int, released: date, locations: pd.DataFrame, parents: dict[str, str],
                 factors: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The ``refineries`` and ``refinery_units`` tables."""
    rows = rows.merge(locations[[*PLANT, "refinery_id"]], on=PLANT, how="left", validate="many_to_one")
    unplaced = rows[rows.refinery_id.isna()].drop_duplicates(PLANT)
    if len(unplaced):
        raise ValueError(f"{len(unplaced)} of the plants in the {year} report have no position yet: {'; '.join(_plant(r) for _, r in unplaced.iterrows())}. "
                         f"Run tools/match_refineries.py and add them to {LOCATIONS}")
    units = _units(rows)
    plants = rows.drop_duplicates("refinery_id")[["refinery_id", "corporation", "padd", "district"]]
    plants = plants.merge(locations.assign(site=locations.site_name), on="refinery_id")
    plants["parent"] = plants.corporation.map(lambda c: parents.get(c, c))

    current = rows[rows.year_basis == "current"]

    def capacity(ids: tuple[str, ...], unit: str) -> pd.Series:
        """Total for each plant. The workbook has no line for a unit that a plant lacks; EIA's printed tables show it as 0."""
        some = current[current.unit_id.isin(ids) & (current.unit == unit)]
        return plants.refinery_id.map(some.groupby("refinery_id").value.sum()).fillna(0.0)

    plants["cdu_operable_bcd"] = capacity(("CDU",), "b/cd")
    plants["cdu_operating_bcd"] = capacity(("CDU_OPERATING",), "b/cd")
    plants["cdu_idle_bcd"] = capacity(("CDU_IDLE",), "b/cd")
    plants["cdu_bsd"] = capacity(("CDU",), "b/sd")
    split = plants.cdu_operating_bcd + plants.cdu_idle_bcd
    if (split != plants.cdu_operable_bcd).any():
        raise ValueError(f"operating and idle capacity do not add up for {', '.join(plants.refinery_id[split != plants.cdu_operable_bcd])}")
    plants["operating_classification"] = np.select(
        [plants.cdu_idle_bcd == 0, plants.cdu_operating_bcd > 0], ["operating", "partly idle"], "idle")
    plants["padd_share"] = plants.cdu_operable_bcd / plants.groupby("padd").cdu_operable_bcd.transform("sum")
    plants["us_share"] = plants.cdu_operable_bcd / plants.cdu_operable_bcd.sum()
    plants["capacity_date"], plants["released"] = (pd.Timestamp(d).as_unit("ns") for d in (date(year, 1, 1), released))
    plants["has_cdu"] = plants.cdu_operable_bcd > 0
    for name, (suffix, ids) in SUMMARY.items():
        plants[f"{name}_{suffix}"] = capacity(ids, COLUMN_UNIT[suffix])
        plants[f"has_{name}"] = plants[f"{name}_{suffix}"] > 0
    plants = plants.merge(complexity(units, factors), left_on="refinery_id", right_index=True, how="left")
    columns = ["refinery_id", "name", "operator", "parent", "site", "state", "padd", "district", "lat", "lon", "location_basis",
               "operating_classification", "cdu_operable_bcd", "cdu_operating_bcd", "cdu_idle_bcd", "cdu_bsd", "capacity_date", "released", "padd_share", "us_share",
               "complexity_index", "complexity_basis", "complexity_unscored",
               "has_cdu", *(f"has_{n}" for n in SUMMARY), *(f"{n}_{s}" for n, (s, _) in SUMMARY.items())]
    return plants[columns].sort_values("refinery_id", ignore_index=True), units


def _units(rows: pd.DataFrame) -> pd.DataFrame:
    units = rows[rows.unit_id.isin(UNITS)].copy()
    units["unit_name"] = units.unit_id.map(lambda u: UNITS[u].name)
    units["unit_group"] = units.unit_id.map(lambda u: UNITS[u].group)
    units["order"] = units.unit_id.map({u: i for i, u in enumerate(UNITS)})
    units = units.sort_values(["refinery_id", "order", "source_label", "year_basis", "unit"], ignore_index=True)
    return units[["refinery_id", "unit_id", "unit_name", "unit_group", "source_label", "basis", "value", "unit", "year_basis"]]


def complexity(units: pd.DataFrame, factors: dict) -> pd.DataFrame:
    """A Nelson-type complexity index for each plant that distils crude oil.

    Each unit's capacity is divided by the plant's crude capacity and multiplied by a factor that
    compares its building cost with that of crude distillation. The index is the sum, so a plant
    that only distils scores 1. Both capacities are in barrels per stream day, because EIA gives
    calendar-day figures for only a few units. The file explains the factors and their limits.
    """
    scored, unscored = factors["factors"], factors["no_factor"]
    now = units[(units.year_basis == "current") & (units.unit != "b/cd")]
    unexplained = set(now.unit_id) - set(scored) - set(unscored) - set(factors["counted_elsewhere"])
    if unexplained:
        raise ValueError(f"{FACTORS} has neither a factor nor a reason for {', '.join(sorted(unexplained))}")
    crude = now[now.unit_id == "CDU"].set_index("refinery_id").value
    counted = now[now.unit_id.isin(scored)]
    wrong = counted[counted.unit != counted.unit_id.map(lambda u: scored[u]["unit"])]
    if len(wrong):
        raise ValueError(f"{FACTORS} expects another unit of measure for {', '.join(sorted(set(wrong.unit_id)))}")
    weight = counted.unit_id.map(lambda u: scored[u]["factor"] * scored[u].get("scale", 1))
    points = counted.value * weight / counted.refinery_id.map(crude)
    out = pd.DataFrame(index=pd.Index(units.refinery_id.unique(), name="refinery_id"))
    out["complexity_index"] = points.groupby(counted.refinery_id).sum(min_count=1).round(2)
    has_index = out.complexity_index.notna()
    out["complexity_basis"] = np.where(has_index, f"ESTIMATED with {factors['vintage']} factors and stream-day capacity",
                                       "UNAVAILABLE: this plant has no crude distillation unit")
    left_out = now[now.unit_id.isin(unscored)].groupby("refinery_id").unit_id.unique().map(", ".join)
    out["complexity_unscored"] = left_out.reindex(out.index).fillna("")
    return out


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------
AREA_CODES = {r.id: r.eia_new for r in REGIONS.values() if r.level in ("national", "padd")}
UNIT_CODES = {"b/cd": "4", "b/sd": "5", "MMcf/d": "6", "st/d": "S"}
COUNT_CODES = {"operable": "8O0", "operating": "8OO", "idle": "8OI"}
CRUDE_CODES = ("8D0", "8DO", "8DI")
#: Totals that EIA publishes for a group of lines. In calendar days it often gives only the group.
GROUP_CODES: dict[str, tuple[str, ...]] = {
    "8CTC0": ("8CTCD", "8CTCF"), "8CH0": ("8CHD", "8CHG", "8CHR"), "8CR0": ("8CRH", "8CRL"),
    "8CD0": tuple(code for unit, code in LABELS.values() if unit.startswith("HDT_")),
}
TOLERANCE = 0.01          # largest gap from EIA's monthly survey that needs no explanation


def our_totals(rows: pd.DataFrame, plants: pd.DataFrame) -> pd.Series:
    """Totals from the workbook for the US and each PADD and state, by EIA's own codes: line, area and unit."""
    current = rows[rows.year_basis == "current"]
    capacity = current.assign(code=current.source_label.map(lambda s: LABELS[s][1]), unit=current.unit.map(UNIT_CODES))
    groups = [capacity[capacity.code.isin(parts)].assign(code=code) for code, parts in GROUP_CODES.items()]
    idle = plants.operating_classification == "idle"
    counts = [some.assign(code=COUNT_CODES[kind], unit="C", value=1.0)
              for kind, some in {"operable": plants, "operating": plants[~idle], "idle": plants[idle]}.items()]
    parts = pd.concat([t[["code", "unit", "padd", "state", "value"]] for t in (capacity, *groups, *counts)])
    areas = pd.concat([parts.assign(area=AREA_CODES["US"]), parts.assign(area=parts.padd.map(AREA_CODES)), parts.assign(area="S" + parts.state)])
    return areas.groupby(["code", "area", "unit"]).value.sum()


def published_totals(bulk_file: Path, lines: set[tuple[str, str]], year: int) -> pd.Series:
    """EIA's published totals for the same lines, in every PADD and state, so a plant that BARREL lost would show up."""
    areas = [*AREA_CODES.values(), *(f"S{state}" for state in STATE_TO_PADD)]
    series = {f"PET.8_NA_{code}_{area}_{unit}.A": (code, area, unit) for code, unit in lines for area in areas}
    obs, _ = eia_bulk.read_series(bulk_file, set(series))
    obs = obs[obs.period.dt.year == year].dropna(subset=["value"])
    index = pd.MultiIndex.from_tuples([series[s] for s in obs.source_series_id], names=["code", "area", "unit"])
    return pd.Series(obs.value.to_numpy(), index=index)


def compare_totals(ours: pd.Series, published: pd.Series) -> pd.DataFrame:
    """Both sets of totals side by side.

    An area with no line in the workbook has no capacity, so it counts as zero. Lines that EIA
    publishes for no area at all cannot be compared and are left out, but never the plant
    counts and crude capacity: if those are not published, the comparison has to fail.
    """
    both = pd.concat([ours.rename("ours"), published.rename("eia")], axis=1)
    can_compare = both.eia.notna().groupby(level=["code", "unit"]).transform("any")
    must_compare = both.index.get_level_values("code").isin([*COUNT_CODES.values(), *CRUDE_CODES])
    both = both[(can_compare | must_compare) & (both.fillna(0) != 0).any(axis=1)].fillna({"ours": 0.0})
    return both.assign(same=both.ours == both.eia).sort_index()


def _check_against_published(ctx: IngestContext, rows: pd.DataFrame, plants: pd.DataFrame, year: int) -> None:
    ours = our_totals(rows, plants)
    bulk = ctx.raw.cached(eia_bulk.SOURCE, eia_bulk.FILES["PET"])
    if bulk is None:
        raise SourceUnavailable("EIA's bulk petroleum file is not on disk, so the refinery totals cannot be checked")
    both = compare_totals(ours, published_totals(bulk.path, {(code, unit) for code, _, unit in ours.index}, year))
    large = both[both.index.get_level_values("area").isin(AREA_CODES.values())]      # the US and the PADDs

    def us(code: str, unit: str) -> float:
        return ours.get((code, AREA_CODES["US"], unit), 0.0)

    counts = large[large.index.get_level_values("code").isin(COUNT_CODES.values())]
    ctx.build.check("refinery count matches EIA's published count", bool(counts.same.all()),
                    f"{us('8O0', 'C'):.0f} refineries on 1 January {year}: {us('8OO', 'C'):.0f} operating and {us('8OI', 'C'):.0f} idle; compared for the US and every PADD")
    crude = large[large.index.get_level_values("code").isin(CRUDE_CODES)]
    ctx.build.check("refinery crude capacity matches EIA's published total", bool(crude.same.all()),
                    f"{us('8D0', '4'):,.0f} barrels per calendar day and {us('8D0', '5'):,.0f} per stream day; compared for the US and every PADD")
    different = both[~both.same]
    ctx.build.check("refinery units match EIA's published totals", different.empty,
                    f"{both.same.sum()} of {len(both)} totals by unit, state, PADD and US are equal"
                    + "".join(f"; {' '.join(i)}: {r.ours:,.0f} against {r.eia:,.0f}" for i, r in different.head(3).iterrows()), critical=False)


def monthly_gaps(plants: pd.DataFrame, monthly: pd.DataFrame, year: int) -> pd.DataFrame:
    """The report against BARREL's monthly operable capacity, in kb/d, for January and for the latest month.

    ``monthly`` has the columns ``key``, ``period`` and ``value``. Refiners report the same capacity
    on the first day of each month in a separate survey, and EIA rounds the totals to whole kb/d.
    """
    regions = pd.concat([plants.assign(region=r) for r in ("US", plants.padd, plants.district)]).drop_duplicates(["refinery_id", "region"])
    out = pd.DataFrame({"report": regions.groupby("region").cdu_operable_bcd.sum() / 1000})
    series = monthly.assign(region=monthly.key.str.split(".").str[-1]).sort_values("period")
    out["january"] = series[series.period == pd.Timestamp(year, 1, 31)].set_index("region").value
    out["latest"] = series.groupby("region").value.last()          # ``last`` skips months without a value
    out["january_gap"] = out.report / out.january - 1
    out["change"] = out.latest - out.report
    return out


def _check_against_monthly(ctx: IngestContext, plants: pd.DataFrame, year: int) -> None:
    keys = [f"M.capacity_operable.CRUDE.{r}" for r in ("US", *PADDS, *REFINING_DISTRICTS)]
    monthly = pd.read_parquet(ctx.build.folder / "obs.parquet", columns=["key", "period", "value"], filters=[("key", "in", keys)])
    monthly = monthly[monthly.period >= pd.Timestamp(year, 1, 1)].dropna(subset=["value"])
    if monthly.empty:
        ctx.build.check("refinery capacity by PADD matches January's monthly data", False, f"BARREL has no monthly capacity for {year}", critical=False)
        return
    gaps = monthly_gaps(plants, monthly, year)
    padds, districts = gaps.reindex(list(PADDS)), gaps[gaps.index.str.startswith("RD_")]
    ctx.build.check("refinery capacity by PADD matches January's monthly data", bool((padds.january_gap.abs() <= TOLERANCE).all()),
                    "; ".join(f"{p} {r.report:,.1f} against {r.january:,.0f} kb/d ({r.january_gap:+.2%})" for p, r in padds.iterrows()), critical=False)
    worst = districts.loc[districts.january_gap.abs().fillna(np.inf).idxmax()]
    ctx.build.check("refinery capacity by refining district matches January's monthly data", bool((districts.january_gap.abs() <= TOLERANCE).all()),
                    f"{len(districts)} districts; largest gap {worst.name}, {worst.report:,.1f} against {worst.january:,.0f} kb/d ({worst.january_gap:+.2%})", critical=False)
    moved = padds[(padds.change / padds.report).abs() > TOLERANCE]
    ctx.build.check("refinery list still matches the latest monthly capacity", moved.empty,
                    f"The list shows 1 January {year}. By {monthly.period.max():%B %Y} operable capacity had changed by "
                    + "; ".join(f"{r.change:+,.0f} kb/d in {p}" for p, r in (moved if len(moved) else padds).iterrows())
                    + ". EIA does not name the plants that changed.", critical=False)


def _check_complexity(ctx: IngestContext, plants: pd.DataFrame, factors: dict) -> None:
    """Our index beside the ratings that some companies publish. A wrong unit or factor would break the order."""
    company = pd.Series({plant: r["rating"] for plant, r in factors["comparison"]["ratings"].items()})
    both = pd.DataFrame({"ours": plants.set_index("refinery_id").complexity_index, "company": company}).dropna()
    order = both.ours.corr(both.company, method="spearman")
    ctx.build.check("complexity index ranks refineries as their owners do", bool(order >= 0.8),
                    f"{len(both)} plants with a published company rating; rank correlation {order:.2f}; "
                    f"our index is {(both.ours - both.company).mean():+.1f} on average", critical=False)


# ---------------------------------------------------------------------------
# Stage
# ---------------------------------------------------------------------------
def ingest(ctx: IngestContext) -> None:
    """Write ``refineries`` and ``refinery_units``, and check them against EIA's own totals."""
    f, _ = fetch_report(ctx.raw, date.today())
    ctx.used(f)
    folder = ctx.settings.reference_dir
    rows, year = read_report(f.path)
    locations = load_locations(folder / LOCATIONS)
    parents = pd.read_csv(folder / PARENTS, dtype=str).set_index("corporation").parent.to_dict()
    factors = json.loads((folder / FACTORS).read_text(encoding="utf-8"))
    # For a report newer than this code, the day of the first download is the latest that the release can be.
    released = RELEASED.get(year) or date.fromisoformat(f.retrieved_at[:10])
    plants, units = build_tables(rows, year, released, locations, parents, factors)

    check = ctx.build.check
    _check_against_published(ctx, rows, plants, year)
    _check_against_monthly(ctx, plants, year)
    _check_complexity(ctx, plants, factors)
    check("every refinery has a position inside its state", bool(in_state(plants).all()),
          f"{len(plants)} plants: " + ", ".join(f"{n} {basis}" for basis, n in plants.location_basis.value_counts().items()))
    sums = [*plants.groupby("padd").padd_share.sum(), plants.us_share.sum()]
    check("refinery capacity shares add up to one", bool(np.allclose(sums, 1)), f"{plants.padd.nunique()} PADDs and the US")
    gone = locations[~locations.refinery_id.isin(plants.refinery_id)]
    check("every plant in the location list is in the report", gone.empty,
          f"{len(plants)} plants" if gone.empty else f"no longer reported: {', '.join(gone.refinery_id)}", critical=False)
    untidy = sorted(set(rows.corporation) - set(parents))
    check("every refinery owner has a tidy name", not untidy,
          f"{rows.corporation.nunique()} owners" if not untidy else f"shown as EIA prints them: {'; '.join(untidy)}", critical=False)

    ctx.build.write("refineries", plants)
    ctx.build.write("refinery_units", units)
