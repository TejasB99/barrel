"""Check the list of refinery positions, and help to extend it when EIA publishes a new report.

    python tools/match_refineries.py            compare the list with its sources; change nothing
    python tools/match_refineries.py --write    also take EIA's positions and the check distances again

EIA's capacity report gives a company, a town and a state for each plant, but no position.
``data/reference/refinery_locations.csv`` joins each plant to a position and keeps the evidence:

``atlas``     The point comes from EIA's own refinery map, dated 1 January 2021. EIA offers nothing newer
              without an account. For the 2026 report it lacked 6 of the 130 plants and showed 13 others in
              the wrong place, so every point was compared with USGS aerial imagery, and with EPA's
              position for the plant where there is one.
``manual``    EIA's point was missing or wrong. The row cites the better source, and the note says why.

``check_source`` and ``check_km`` give a second, independent position and how far away it is. A kilometre
is normal: one source may use the gate and the other the middle of a large site.

When EIA publishes a new report
    1. Run this tool. It lists the plants that have no row yet, with likely matches.
    2. If a plant only has a new name, change ``company`` or ``site`` in its row. Keep ``refinery_id``.
    3. For a new plant, add a row with ``refinery_id``, ``name``, ``company``, ``site``, ``state``, ``operator``
       and ``site_name``. If EIA's map has it, set ``location_basis`` to ``atlas`` and give ``eia_site_id``.
       Otherwise find the position, set ``manual`` and fill in the source columns.
    4. Run this tool with ``--write``, then look at each new point on aerial imagery.
    5. cd backend && ../.venv/Scripts/python.exe -m barrel.ingest.build --only refineries
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date

import pandas as pd
from geo_common import CACHE_HOURS, RawStore, atomic_write_bytes, check_zip, distance_km, get_settings
from geo_shapefile import read_zip
from shapely.geometry import Point

from barrel.connectors import refineries as R

LAYER_URL = "https://www.eia.gov/maps/map_data/Petroleum_Refineries_US_EIA.zip"
LAYER_SOURCE = {
    "source_publisher": "U.S. Energy Information Administration",
    "source_title": "Petroleum Refineries, U.S. Energy Atlas layer (shapefile)",
    "source_url": LAYER_URL,
    "source_date": "2021-01-01",
}
EPA_URL = "https://data.epa.gov/efservice/PUB_DIM_FACILITY"
EPA_YEAR = 2023                  # the newest year that EPA has published
EPA_CHECK = "EPA GHGRP facility {}"
COUNTIES_URL = "https://www2.census.gov/geo/tiger/GENZ2021/shp/cb_2021_us_county_500k.zip"
FAR_KM = 2.5                     # an EIA point farther than this from EPA's deserves a look
COMMON_WORDS = set("AND CO COMPANY CORP INC LLC LP LTD OF OIL PETROLEUM REFG REFINERY REFINING THE US USA".split())


# ---------------------------------------------------------------------------
# Sources
# ---------------------------------------------------------------------------
def read_layer(raw: RawStore) -> pd.DataFrame:
    """EIA's refinery map, by its own site number. It also shows St. Croix in the Virgin Islands, which the report leaves out."""
    f = raw.fetch("eia_atlas", "Petroleum_Refineries_US_EIA.zip", LAYER_URL, check=check_zip, max_age_hours=CACHE_HOURS)
    rows = [{"id": int(a["site_id"]), "company": a["Company"], "site": a["Site"], "state": R.STATES[a["State"]][0], "lat": g.y, "lon": g.x}
            for a, g in read_zip(f.path, keep=lambda a: a["State"] in R.STATES)]
    return pd.DataFrame(rows).set_index("id", verify_integrity=True)


def read_epa(raw: RawStore, wanted: set[int]) -> pd.DataFrame:
    """Facilities that report to EPA's Greenhouse Gas Reporting Program: all refineries, plus the ids we ask for."""
    records = _epa(raw, f"refineries_{EPA_YEAR}.json", f"YEAR/{EPA_YEAR}/NAICS_CODE/324110")
    for facility in sorted(wanted - {r["facility_id"] for r in records}):       # filed under another industry, or closed
        records += _epa(raw, f"facility_{facility}.json", f"FACILITY_ID/{facility}")
    table = pd.DataFrame(records).dropna(subset=["latitude", "longitude"]).sort_values("year").drop_duplicates("facility_id", keep="last")
    table = table.rename(columns={"facility_id": "id", "facility_name": "company", "city": "site", "latitude": "lat", "longitude": "lon"})
    return table.set_index("id")[["company", "site", "state", "lat", "lon"]]


def _epa(raw: RawStore, name: str, query: str) -> list[dict]:
    def check(data: bytes) -> None:
        if not json.loads(data):
            raise ValueError("no facilities")

    f = raw.fetch("epa_ghgrp", name, f"{EPA_URL}/{query}/JSON", check=check, max_age_hours=CACHE_HOURS)
    return json.loads(f.path.read_bytes())


def inside_state(raw: RawStore, locations: pd.DataFrame) -> pd.Series:
    """Whether each point lies in a county of its own state. Stricter than the bounding boxes that the refresh uses."""
    f = raw.fetch("geo_census", "cb_2021_us_county_500k.zip", COUNTIES_URL, check=check_zip, max_age_hours=CACHE_HOURS)
    points = [Point(float(lon), float(lat)) for lat, lon in zip(locations.lat, locations.lon)]
    inside = pd.Series(False, index=locations.index)
    for county, shape in read_zip(f.path, keep=lambda a: a["STUSPS"] in set(locations.state)):
        for i, point in zip(locations.index, points):
            inside[i] |= locations.state[i] == county["STUSPS"] and shape.covers(point)
    return inside


# ---------------------------------------------------------------------------
# Matching
# ---------------------------------------------------------------------------
def _words(*texts: str) -> set[str]:
    text = "".join(c if c.isalnum() else " " for c in " ".join(texts).upper())
    return set(text.split()) - COMMON_WORDS


def candidates(plant: pd.Series, places: pd.DataFrame, limit: int = 3) -> pd.DataFrame:
    """The places in the same state whose company and town share the most words with the plant."""
    mine = _words(plant.company, plant.site)
    same_state = places[places.state == plant.state]
    score = [len(mine & _words(r.company, r.site)) / len(mine | _words(r.company, r.site)) for r in same_state.itertuples()]
    return same_state.assign(score=score).query("score > 0").nlargest(limit, "score")


def refresh(locations: pd.DataFrame, layer: pd.DataFrame, epa: pd.DataFrame, today: date) -> pd.DataFrame:
    """The list with EIA's positions and EPA's distances taken again. A position found by hand is never changed."""
    out = locations.copy()
    for i, row in locations.iterrows():
        if row.location_basis == "atlas":
            point = layer.loc[int(row.eia_site_id)]
            new = {"lat": _text(point.lat), "lon": _text(point.lon), "source_record": f"site_id {row.eia_site_id}", **LAYER_SOURCE}
            if any(row[k] != v for k, v in new.items()):
                out.loc[i, [*new, "accessed"]] = [*new.values(), today.isoformat()]
        check = EPA_CHECK.format(row.epa_ghgrp_id)
        if row.epa_ghgrp_id and row.check_source in ("", check):
            other = epa.loc[int(row.epa_ghgrp_id)]
            km = distance_km(float(out.lon[i]), float(out.lat[i]), other.lon, other.lat)
            out.loc[i, ["check_source", "check_km"]] = check, f"{km:.2f}"
    return out


def _text(degrees: float) -> str:
    return f"{degrees:.6f}".rstrip("0")


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------
def describe(year: int, plants: pd.DataFrame, locations: pd.DataFrame, updated: pd.DataFrame, inside: pd.Series,
             layer: pd.DataFrame, epa: pd.DataFrame) -> bool:
    """Print what the comparison shows. Returns False if something needs a person."""
    both = plants.merge(locations[R.PLANT], on=R.PLANT, how="outer", indicator=True)
    new, gone = both[both._merge == "left_only"], both[both._merge == "right_only"]
    print(f"EIA's report for 1 January {year} has {len(plants)} plants. The list has {len(locations)}.")
    print(f"\nPlants without a row in the list: {len(new)}")
    for _, plant in new.iterrows():
        print(f"  {plant.company} | {plant.site} | {plant.state}")
        for title, places in (("a row of our list, perhaps under an old name", locations.merge(gone[R.PLANT], on=R.PLANT)),
                              ("EIA map site_id", layer.reset_index()), ("EPA facility", epa.reset_index())):
            for c in candidates(plant, places).itertuples():
                print(f"    {title} {getattr(c, 'refinery_id', None) or c.id}: {c.company}, {c.site} ({float(c.lat):.4f}, {float(c.lon):.4f})")
    print(f"\nRows that are no longer in the report: {len(gone)}")
    for _, plant in gone.iterrows():
        print(f"  {plant.company} | {plant.site} | {plant.state}")

    print(f"\nPoints inside their own state: {inside.sum()} of {len(inside)}")
    for i in inside.index[~inside]:
        print(f"  outside: {updated.refinery_id[i]} ({updated.lat[i]}, {updated.lon[i]}) is not in {updated.state[i]}")
    moved = updated.index[(updated[["lat", "lon"]] != locations[["lat", "lon"]]).any(axis=1)]
    print(f"\nPoints that EIA's map now places elsewhere: {len(moved)}")
    for i in moved:
        print(f"  {updated.refinery_id[i]}: {locations.lat[i]}, {locations.lon[i]} -> {updated.lat[i]}, {updated.lon[i]}")
    km = pd.to_numeric(updated.check_km)
    atlas = km[updated.location_basis == "atlas"].dropna()
    print(f"\nEIA's points against a second source: {len(atlas)} compared, median {atlas.median():.2f} km, largest {atlas.max():.2f} km "
          f"({updated.refinery_id[atlas.idxmax()]})")
    far = atlas[atlas > FAR_KM]
    for i in far.index:
        print(f"  look again: {updated.refinery_id[i]} is {far[i]:.1f} km from {updated.check_source[i]}")
    return new.empty and gone.empty and bool(inside.all()) and far.empty


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check the refinery location list against its sources.")
    parser.add_argument("--write", action="store_true", help="save EIA's positions and the check distances")
    args = parser.parse_args(argv)
    settings = get_settings()
    raw, path = RawStore(settings), settings.reference_dir / R.LOCATIONS

    report, _ = R.fetch_report(raw, date.today())
    rows, year = R.read_report(report.path)
    locations = pd.read_csv(path, dtype=str, keep_default_na=False)
    layer = read_layer(raw)
    epa = read_epa(raw, {int(i) for i in locations.epa_ghgrp_id if i})
    updated = refresh(locations, layer, epa, date.today())
    good = describe(year, rows.drop_duplicates(R.PLANT)[R.PLANT], locations, updated, inside_state(raw, updated), layer, epa)

    changed = int((updated != locations).any(axis=1).sum())
    if args.write and changed:
        atomic_write_bytes(path, updated.to_csv(index=False, lineterminator="\n").encode("utf-8"))
    print(f"\n{changed} rows {'updated' if args.write else 'would change with --write'}.")
    print("Nothing needs attention." if good else "Some plants need attention: see above.")
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
