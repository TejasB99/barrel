"""State-level demand from EIA's State Energy Data System (SEDS).

SEDS answers "where are products consumed". It is annual, covers the 50 states and the
District of Columbia, and runs one to one and a half years behind.

The ``state_demand`` table
    One row for each state, year, product and sector.

    sector              ``TOTAL``, ``TRANSPORTATION``, ``RESIDENTIAL``, ``COMMERCIAL``,
                        ``INDUSTRIAL`` or ``ELECTRIC``. ``TOTAL`` already holds the others,
                        so never add it to them.
    kb                  Thousand barrels in the year.
    kbd                 Thousand barrels per day, with the real number of days in the year.
    source_series_id    EIA's series. ``SEDS.MGTCP.TX.A`` is motor gasoline, total, Texas.

    There is no row for the United States, so a sum over states never counts a barrel twice.
    Six power-plant values from the 1970s are slightly negative. EIA calculates them as a
    difference and does not correct them, so BARREL keeps them.

What the numbers mean
    EIA starts from the national product supplied of each fuel and shares it between states
    and sectors. Its technical notes say: "No source data on state-level product supplied by
    sector are available, so SEDS estimates them." The US total is therefore implied demand,
    and every state figure is an ESTIMATE.

    Fuel counts where it was sold or loaded, not where it was burned. Jet fuel counts in the
    state of the airport, and diesel in the state where the truck filled up.

    ``DEFINITIONS`` explains what each product covers and where it differs from BARREL's
    monthly product supplied.

Why states do not add up to a PADD's product supplied
    EIA shares national demand by sales, tax and survey data. The Petroleum Supply Monthly
    derives PADD demand from supply, stocks and movements. The two agree for the US and differ
    for regions. In 2024 the states of PADD 5 added up to 43% more distillate than the PADD's
    own product supplied, and those of PADD 2 to 11% less. Gasoline differed by 3% to 10%. Use
    this table to compare states, and the monthly balance for a region's demand.

Series names
    An EIA code (MSN) has five letters: two for the fuel, two for the sector or activity, and
    ``P`` for physical units. BARREL checks every code against the name EIA gives it.
"""

from __future__ import annotations

import calendar
import io
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from ..core.taxonomy import STATE_TO_PADD, DataClass
from . import eia_bulk

if TYPE_CHECKING:
    from ..ingest.build import IngestContext

FILE = "SEDS.zip"
URL = f"{eia_bulk.BASE_URL}/{FILE}"
TECHNICAL_NOTES = "https://www.eia.gov/state/seds/sep_use/notes/use_petrol.pdf"
DATA_CLASS = DataClass.ESTIMATED
COLUMNS = ["state", "year", "product", "sector", "kb", "kbd", "source_series_id"]

#: EIA code -> our product and sector, and words that EIA's own series name must contain.
SERIES: dict[str, tuple[str, str, str]] = {
    "MGTCP": ("GASOLINE", "TOTAL", "motor gasoline total consumption"),
    "MGACP": ("GASOLINE", "TRANSPORTATION", "motor gasoline consumed by the transportation sector"),
    "MGCCP": ("GASOLINE", "COMMERCIAL", "motor gasoline consumed by the commercial sector"),
    "MGICP": ("GASOLINE", "INDUSTRIAL", "motor gasoline consumed by the industrial sector"),
    "DFTCP": ("DISTILLATE", "TOTAL", "distillate fuel oil total consumption"),
    "DFACP": ("DISTILLATE", "TRANSPORTATION", "distillate fuel oil consumed by the transportation sector"),
    "DFRCP": ("DISTILLATE", "RESIDENTIAL", "distillate fuel oil consumed by the residential sector"),
    "DFCCP": ("DISTILLATE", "COMMERCIAL", "distillate fuel oil consumed by the commercial sector"),
    "DFICP": ("DISTILLATE", "INDUSTRIAL", "distillate fuel oil consumed by the industrial sector"),
    "DFEIP": ("DISTILLATE", "ELECTRIC", "distillate fuel oil consumed by the electric power sector"),
    "JFTCP": ("JET", "TOTAL", "jet fuel total consumption"),
    "JFACP": ("JET", "TRANSPORTATION", "jet fuel consumed by the transportation sector"),
    "RFTCP": ("RESID", "TOTAL", "residual fuel oil total consumption"),
    "RFACP": ("RESID", "TRANSPORTATION", "residual fuel oil consumed by the transportation sector"),
    "RFCCP": ("RESID", "COMMERCIAL", "residual fuel oil consumed by the commercial sector"),
    "RFICP": ("RESID", "INDUSTRIAL", "residual fuel oil consumed by the industrial sector"),
    "RFEIP": ("RESID", "ELECTRIC", "residual fuel oil consumed by the electric power sector"),
    "PQTCP": ("PROPANE", "TOTAL", "propane total consumption"),
    "PQACP": ("PROPANE", "TRANSPORTATION", "propane consumed by the transportation sector"),
    "PQRCP": ("PROPANE", "RESIDENTIAL", "propane consumed by the residential sector"),
    "PQCCP": ("PROPANE", "COMMERCIAL", "propane consumed by the commercial sector"),
    "PQICP": ("PROPANE", "INDUSTRIAL", "propane consumed by the industrial sector"),
    "BDSUP": ("BIODIESEL", "TOTAL", "biodiesel product supplied"),
    "BDAUP": ("BIODIESEL", "TRANSPORTATION", "biodiesel product supplied portion to the transportation sector"),
    "BDRUP": ("BIODIESEL", "RESIDENTIAL", "biodiesel product supplied portion to the residential sector"),
    "BDCUP": ("BIODIESEL", "COMMERCIAL", "biodiesel product supplied portion to the commercial sector"),
    "BDEUP": ("BIODIESEL", "ELECTRIC", "biodiesel product supplied portion to the electric power sector"),
    "B1AUP": ("RENEWABLE_DIESEL", "TRANSPORTATION", "renewable diesel product supplied portion to the transportation sector"),
}
#: EIA puts all renewable diesel in transportation and publishes no separate total, so the one series is also the total.
ONLY_SECTOR = {"RENEWABLE_DIESEL": "TRANSPORTATION"}

#: Plain-English scope of each product, for the map's method note.
DEFINITIONS: dict[str, str] = {
    "GASOLINE": "Finished motor gasoline, including the ethanol blended into it. Matches the monthly product supplied of finished gasoline. "
                "Before 1993 EIA undercounted gasoline because it missed some of the ethanol. EIA shares gasoline between states with highway "
                "statistics, and changed that method in 2008, 2015 and 2022, so a state's figure can step in those years.",
    "DISTILLATE": "All grades of diesel and heating oil. Matches monthly product supplied. From 2021 it leaves out biodiesel and renewable diesel "
                  "that no refinery or terminal reported blending. Add those two products to see all diesel demand. This matters most in California, where they were "
                  "46% of the total in 2024. EIA's survey of distillate sales ended with 2020, so later sector and state shares rest on models and older shares.",
    "JET": "Jet fuel loaded in the state, including fuel for flights that leave the country. Matches monthly product supplied of kerosene-type jet fuel "
           "from 2005. Until 2004 it also holds naphtha-type jet fuel, which the monthly series leaves out. Before 1983 the total also holds jet fuel burned in power plants.",
    "RESID": "Residual fuel oil, mostly ship fuel loaded in the state's ports. Matches monthly product supplied. "
             "From 2021 EIA shares it between states with averages from 2017 to 2019.",
    "PROPANE": "Propane without propylene, from 2010. Industrial use includes propane that petrochemical plants turn into other products.",
    "BIODIESEL": "Biodiesel that no refinery or terminal reported blending into diesel, from 2021. It is not in DISTILLATE, so the two can be added.",
    "RENEWABLE_DIESEL": "Renewable diesel that no refinery or terminal reported blending into diesel, from 2021. It is not in DISTILLATE, so the two can be added. "
                        "EIA assigns all of it to California, Oregon and Washington.",
}

#: The monthly US series that each total should match, and the first year in which the definitions agree.
MONTHLY_TWIN: dict[str, tuple[str, int]] = {
    "GASOLINE": ("M.product_supplied.GASOLINE_FIN.US", 1993),
    "DISTILLATE": ("M.product_supplied.DISTILLATE.US", 1993),
    "JET": ("M.product_supplied.JET.US", 2005),
    "RESID": ("M.product_supplied.RESID.US", 1993),
    "BIODIESEL": ("M.product_supplied.BIODIESEL.US", 2021),
    "RENEWABLE_DIESEL": ("M.product_supplied.RENEWABLE_DIESEL.US", 2021),
}
#: SEDS is rounded to whole thousand barrels, so 51 states can differ from the US figure by about 26.
ROUNDING = 0.5
#: EIA can revise the monthly data after it builds SEDS. A larger gap than this share means that a definition changed.
MONTHLY_TOLERANCE = 0.005
JET_IN_POWER_PLANTS_UNTIL = 1982


def _check_file(data: bytes) -> None:
    """Raise unless the bytes are the SEDS bulk archive."""
    with zipfile.ZipFile(io.BytesIO(data)) as z, z.open(z.namelist()[0]) as f:
        first = f.readline(200)
    if not first.startswith(b'{"series_id":"SEDS.'):
        raise ValueError("this is not the SEDS bulk file")


def read_file(path: Path) -> pd.DataFrame:
    """Every series we need, for the states and for ``US``, with our own names."""
    places = [*STATE_TO_PADD, "US"]
    obs, meta = eia_bulk.read_series(path, {f"SEDS.{code}.{place}.A" for code in SERIES for place in places})
    _check_names(meta, places)
    parts = obs.source_series_id.str.split(".", expand=True)
    table = pd.DataFrame({
        "state": parts[2], "year": obs.period.dt.year.astype("int64"),
        "product": parts[1].map(lambda c: SERIES[c][0]), "sector": parts[1].map(lambda c: SERIES[c][1]),
        "kb": obs.value, "source_series_id": obs.source_series_id,
    }).dropna(subset=["kb"])                                 # EIA writes a real zero as 0, so an empty value means "not reported"
    for product, sector in ONLY_SECTOR.items():
        table = pd.concat([table, table[(table["product"] == product) & (table.sector == sector)].assign(sector="TOTAL")])
    table["kbd"] = table.kb / np.where(table.year.map(calendar.isleap), 366, 365)
    return table[COLUMNS].sort_values(["state", "product", "sector", "year"], ignore_index=True)


def _check_names(meta: dict[str, eia_bulk.SeriesMeta], places: list[str]) -> None:
    """Stop if EIA dropped a series, renamed it or changed its unit. A wrong code would put one fuel's numbers under another's name."""
    wrong = []
    for code, (_, _, words) in SERIES.items():
        for place in places:
            m = meta.get(f"SEDS.{code}.{place}.A")
            if m is None or words not in m.name.lower() or m.units.lower() != "thousand barrels":
                wrong.append(f"{code}.{place}: {'missing' if m is None else f'{m.name!r} in {m.units!r}'}")
    if wrong:
        raise ValueError(f"{len(wrong)} SEDS series are not what BARREL expects, for example {'; '.join(wrong[:3])}")


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------
def state_sum_gap(table: pd.DataFrame) -> pd.Series:
    """Sum of the states minus EIA's US figure, for each product, sector and year."""
    keys = ["product", "sector", "year"]
    us = table[table.state == "US"].set_index(keys).kb
    return (table[table.state != "US"].groupby(keys).kb.sum() - us).dropna()


def sector_gap(table: pd.DataFrame) -> pd.Series:
    """Total minus the sum of the sectors, for each place, product and year.

    Early jet fuel is left out: its total holds power-plant use that SEDS does not list as a sector.
    """
    rows = table[~((table["product"] == "JET") & (table.year <= JET_IN_POWER_PLANTS_UNTIL))]
    keys = ["state", "product", "year"]
    total = rows[rows.sector == "TOTAL"].set_index(keys).kb
    return (total - rows[rows.sector != "TOTAL"].groupby(keys).kb.sum()).dropna()


def monthly_gap(table: pd.DataFrame, monthly: pd.DataFrame) -> pd.DataFrame:
    """US total against twelve months of BARREL's own product supplied, where the definitions agree.

    ``monthly`` has the columns ``key``, ``period`` and ``native`` (thousand barrels in the month).
    """
    us = table[(table.state == "US") & (table.sector == "TOTAL")]
    by_year = monthly.dropna(subset=["native"]).groupby([monthly.key, monthly.period.dt.year]).native.agg(["sum", "size"])
    rows = []
    for product, (key, since) in MONTHLY_TWIN.items():
        for _, r in us[(us["product"] == product) & (us.year >= since)].iterrows():
            if (key, r.year) in by_year.index and by_year.loc[(key, r.year), "size"] == 12:
                rows.append((product, r.year, r.kb, by_year.loc[(key, r.year), "sum"]))
    out = pd.DataFrame(rows, columns=["product", "year", "seds_kb", "monthly_kb"])
    out["gap_kb"] = out.seds_kb - out.monthly_kb
    out["gap_share"] = out.gap_kb.abs() / out.monthly_kb.abs()
    return out


def ingest(ctx: IngestContext) -> None:
    """Write ``state_demand`` and check it against the US totals and the monthly balance."""
    f = ctx.raw.fetch(eia_bulk.SOURCE, FILE, URL, check=_check_file)
    ctx.used(f)
    table = read_file(f.path)
    check = ctx.build.check

    latest = table[(table.sector == "TOTAL") & (table.state != "US")].groupby("product").year.max()
    covered = table[(table.sector == "TOTAL") & (table.state != "US")].groupby(["product", "year"]).state.nunique()
    check("state demand covers every state", bool((covered == len(STATE_TO_PADD)).all()),
          f"{len(STATE_TO_PADD)} places for {len(latest)} products, up to {latest.min()}")
    gap = state_sum_gap(table)
    check("states add up to the US", bool(gap.abs().max() <= ROUNDING * (len(STATE_TO_PADD) + 1)),
          f"{len(gap)} product, sector and year totals; largest gap {gap.abs().max():.0f} thousand barrels in a year (rounding)")
    sectors = sector_gap(table)
    check("sectors add up to the state total", bool(sectors.abs().max() <= ROUNDING * 6),
          f"{len(sectors)} totals; largest gap {sectors.abs().max():.0f} thousand barrels in a year (rounding)")
    negative = table[(table.kb < 0) & (table.state != "US")]
    check("no negative state demand since 1983", not bool((negative.year > JET_IN_POWER_PLANTS_UNTIL).any()),
          f"{len(negative)} earlier values are slightly negative, as EIA publishes them", critical=False)

    obs = ctx.build.folder / "obs.parquet"
    if obs.exists():
        keys = [key for key, _ in MONTHLY_TWIN.values()]
        years = monthly_gap(table, pd.read_parquet(obs, columns=["key", "period", "native"], filters=[("key", "in", keys)]))
        worst = years.loc[years.gap_share.idxmax()] if len(years) else None
        check("state demand matches monthly product supplied", worst is not None and bool(worst.gap_share <= MONTHLY_TOLERANCE),
              "no full year to compare" if worst is None else
              f"{len(years)} US product-years; largest gap {worst.gap_share:.2%} ({worst['product'].lower()}, {worst.year}, {worst.gap_kb:+,.0f} thousand barrels)", critical=False)

    ctx.build.write("state_demand", table[table.state != "US"].reset_index(drop=True))
