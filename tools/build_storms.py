"""Build ``data/geo/storms.json``: Atlantic storms since 2000 that came near the US Gulf or East Coast.

The source is HURDAT2, the best-track file of the National Hurricane Center (NHC). A best
track is the corrected history of a storm. NHC works it out after the storm, so it can
differ from what people knew on the day. Do not use it to test a forecast as if it had
been known at the time.

NHC adds each season in the following spring. Run this again then:

    .venv/Scripts/python.exe tools/build_storms.py

A storm is included if its wind was at least 34 knots, the strength of a tropical storm,
while its centre was within 150 nautical miles of a Gulf or Atlantic state. The rule looks
at wind and not at the type of system, because some storms keep their force after they stop
being tropical. Lee did so in 2023: it passed Maine with winds of 55 to 65 knots. HURDAT2
gives a position every six hours, so the tool draws straight lines between positions and
checks every hour.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from itertools import islice
from pathlib import Path
from typing import Iterator, NamedTuple

import numpy as np
import shapely
from build_geo import write_manifest
from geo_common import PUBLIC_DOMAIN_US, RawStore, atomic_write_bytes, check_zip, get_settings
from geo_shapefile import read_zip
from pyproj import Geod, Transformer
from shapely.geometry.base import BaseGeometry

from barrel.connectors.hazards import hurricane_category
from barrel.core.taxonomy import STATE_TO_PADD, STATE_TO_SUBPADD, DataClass

FIRST_SEASON = 2000
NEAR_NM = 150                # how close a storm must come, in nautical miles
STORM_KT = 34                # tropical-storm strength
LANDFALL_NM = 10             # HURDAT2 rounds positions to 0.1 degree, so a landfall can sit a few miles out at sea
MAX_BYTES = 700_000
METRES_PER_NM = 1852

LISTING_URL = "https://www.nhc.noaa.gov/data/hurdat/"
STATES_URL = "https://www2.census.gov/geo/tiger/GENZ2021/shp/cb_2021_us_state_5m.zip"
FOLDER = "geo_storms"
COAST_STATES = ("TX", "LA", "MS", "AL", "FL", "GA", "SC", "NC", "VA", "MD", "DE", "NJ", "NY", "CT", "RI", "MA", "NH", "ME")
LANDFALL_STATES = (*COAST_STATES, "PR", "VI")

STATUS = {
    "TD": "tropical depression", "TS": "tropical storm", "HU": "hurricane", "SD": "subtropical depression", "SS": "subtropical storm",
    "EX": "extratropical cyclone", "LO": "low pressure area", "WV": "tropical wave", "DB": "disturbance",
}


# ---------------------------------------------------------------------------
# Reading HURDAT2
# ---------------------------------------------------------------------------
class Fix(NamedTuple):
    """One row: where the storm was and how strong."""

    at: datetime
    landfall: bool
    status: str
    lon: float
    lat: float
    wind_kt: int | None
    pressure_mb: int | None


class Storm(NamedTuple):
    id: str                  # basin, number and year, for example AL122005
    name: str
    fixes: list[Fix]


def _degrees(text: str) -> float:
    return float(text[:-1]) * (-1 if text[-1] in "SW" else 1)


def _measured(text: str) -> int | None:
    """HURDAT2 marks a missing wind as -99 and a missing pressure as -999."""
    return None if int(text) < 0 else int(text)


def _fix(line: str) -> Fix:
    day, time, record, status, lat, lon, wind, pressure = (part.strip() for part in line.split(",")[:8])
    if status not in STATUS:
        raise ValueError(f"unknown status {status!r} in: {line[:60]}")
    return Fix(datetime.strptime(day + time, "%Y%m%d%H%M").replace(tzinfo=timezone.utc), record == "L", status,
               _degrees(lon), _degrees(lat), _measured(wind), _measured(pressure))


def parse_hurdat2(text: str) -> Iterator[Storm]:
    """Every storm in the file. Raises if a storm has more or fewer rows than its header says."""
    lines = iter(text.splitlines())
    for header in lines:
        if not header.strip():
            continue
        found = re.fullmatch(r"(AL\d{6}),\s*([^,]+?),\s*(\d+),\s*", header)
        if not found:
            raise ValueError(f"expected the first line of a storm, found: {header[:60]}")
        rows = list(islice(lines, int(found[3])))
        if len(rows) != int(found[3]):
            raise ValueError(f"{found[1]}: the header promises {found[3]} rows, the file has {len(rows)}")
        yield Storm(found[1], found[2].title(), [_fix(row) for row in rows])


def newest_edition(listing: str) -> str:
    """The file with the latest season and, within it, the latest upload date."""
    files = re.findall(r'href="(hurdat2-(?:atl-)?1851-(\d{4})-\d+\.txt)".*?(\d{4}-\d\d-\d\d \d\d:\d\d)', listing)
    if not files:
        raise ValueError("NHC's folder lists no best-track file")
    return max(files, key=lambda f: (f[1], f[2]))[0]


# ---------------------------------------------------------------------------
# Distance to land
# ---------------------------------------------------------------------------
_GLOBE = Geod(ellps="WGS84")
#: A flat map centred on the East Coast. It only finds the nearest point. The distance is then measured on the globe.
_FLAT = Transformer.from_crs("EPSG:4326", "+proj=aeqd +lat_0=33 +lon_0=-82 +datum=WGS84", always_xy=True)


def flatten(shape: BaseGeometry) -> BaseGeometry:
    flat = shapely.transform(shape, lambda xy: np.column_stack(_FLAT.transform(xy[:, 0], xy[:, 1])))
    shapely.prepare(flat)
    return flat


def miles_to(land: BaseGeometry, lon: np.ndarray, lat: np.ndarray) -> np.ndarray:
    """Nautical miles from each point to ``land`` (flattened). Zero on land."""
    points = shapely.points(*_FLAT.transform(lon, lat))
    nearest = shapely.get_coordinates(shapely.shortest_line(land, points))[::2]
    near_lon, near_lat = _FLAT.transform(nearest[:, 0], nearest[:, 1], direction="INVERSE")
    return np.asarray(_GLOBE.inv(lon, lat, near_lon, near_lat)[2]) / METRES_PER_NM


# ---------------------------------------------------------------------------
# One storm
# ---------------------------------------------------------------------------
def _stamp(at: datetime) -> str:
    return at.strftime("%Y-%m-%dT%H:%MZ")


def _category(wind_kt: int | None, status: str) -> int | None:
    return hurricane_category(wind_kt) if status == "HU" else None


def near_coasts(storm: Storm, coasts: dict[str, BaseGeometry]) -> list[dict]:
    """For each EIA region: how close the storm came at 34 knots or more, how strong it was there, and when."""
    start = storm.fixes[0].at
    known = np.array([(f.at - start).total_seconds() / 3600 for f in storm.fixes])
    hours = np.union1d(np.arange(0, known[-1]), known)
    lon, lat = (np.interp(hours, known, [getattr(f, axis) for f in storm.fixes]) for axis in ("lon", "lat"))
    wind = np.interp(hours, known, [f.wind_kt or 0 for f in storm.fixes])
    points = shapely.points(*_FLAT.transform(lon, lat))
    out = []
    for region, land in coasts.items():
        # A quick look on the flat map first, with room for its distortion. Exact distances take much longer.
        maybe = np.flatnonzero((wind >= STORM_KT) & shapely.dwithin(land, points, 1.05 * NEAR_NM * METRES_PER_NM))
        miles = miles_to(land, lon[maybe], lat[maybe])
        near = maybe[miles <= NEAR_NM]
        if near.size:
            first, last = (_stamp(start + timedelta(hours=float(hours[i]))) for i in (near[0], near[-1]))
            out.append({"region": region, "closest_nm": round(float(miles.min())), "max_wind_kt": round(float(wind[near].max())),
                        "from": first, "to": last})
    return out


def landfalls(storm: Storm, states: dict[str, BaseGeometry]) -> list[dict]:
    """Every row that NHC marks as a landfall. ``state`` is null when the coast is not in the United States."""
    out = []
    for f in storm.fixes:
        if not f.landfall:
            continue
        miles = {code: float(miles_to(land, np.array([f.lon]), np.array([f.lat]))[0]) for code, land in states.items()}
        state = min(miles, key=miles.get)
        state = state if miles[state] <= LANDFALL_NM else None
        out.append({"time": _stamp(f.at), "lon": f.lon, "lat": f.lat, "wind_kt": f.wind_kt, "pressure_mb": f.pressure_mb,
                    "status": f.status, "category": _category(f.wind_kt, f.status), "state": state,
                    "region": STATE_TO_SUBPADD.get(state) or STATE_TO_PADD.get(state)})
    return out


def track(storm: Storm, coasts: dict[str, BaseGeometry], states: dict[str, BaseGeometry]) -> dict | None:
    """The storm as a GeoJSON line, or None if it stayed away or stayed weak."""
    near = near_coasts(storm, coasts)
    if not near:
        return None
    winds = [f.wind_kt for f in storm.fixes if f.wind_kt is not None]
    return {
        "type": "Feature",
        "properties": {
            "id": storm.id, "name": storm.name, "year": int(storm.id[-4:]), "max_wind_kt": max(winds),
            "max_category": max((_category(f.wind_kt, f.status) or 0 for f in storm.fixes)) or None,
            "min_pressure_mb": min((f.pressure_mb for f in storm.fixes if f.pressure_mb), default=None),
            "near": near, "landfalls": landfalls(storm, states),
            "times": [_stamp(f.at) for f in storm.fixes], "wind_kt": [f.wind_kt for f in storm.fixes],
            "pressure_mb": [f.pressure_mb for f in storm.fixes], "status": [f.status for f in storm.fixes],
        },
        "geometry": {"type": "LineString", "coordinates": [[f.lon, f.lat] for f in storm.fixes]},
    }


# ---------------------------------------------------------------------------
# The file
# ---------------------------------------------------------------------------
FIELDS = {
    "id": "Basin, storm number and season. BARREL's live storm feed uses the same id",
    "year": "Hurricane season",
    "max_wind_kt": "Highest one-minute wind of the whole storm, in knots",
    "max_category": "Highest Saffir-Simpson category. Null if the storm never was a hurricane",
    "min_pressure_mb": "Lowest central pressure, in millibars",
    "near": ("One entry for each EIA region with a Gulf or Atlantic state that the storm came near. closest_nm is in nautical miles, "
             "and 0 means over land. max_wind_kt is the highest wind while near. from and to are the first and last hour near. "
             "BARREL works all four out along straight lines between the recorded positions"),
    "landfalls": ("Rows that NHC marks L, for landfall. state is a US postal code, PR and VI included, or null outside the United States. "
                  "category is null when the storm was not a hurricane at that moment"),
    "times, wind_kt, pressure_mb, status": "One value for each point of the line, in the same order. Times are UTC",
}


def coast_shapes(path: Path) -> tuple[dict[str, BaseGeometry], dict[str, BaseGeometry]]:
    """Flattened land: the coastal states joined by EIA region, and each state or island territory on its own."""
    shapes = {row["STUSPS"]: shape for row, shape in read_zip(path, lambda row: row["STUSPS"] in LANDFALL_STATES)}
    regions: dict[str, list[BaseGeometry]] = {}
    for code in COAST_STATES:
        regions.setdefault(STATE_TO_SUBPADD.get(code) or STATE_TO_PADD[code], []).append(shapes[code])
    return {r: flatten(shapely.union_all(regions[r])) for r in sorted(regions)}, {code: flatten(s) for code, s in shapes.items()}


def build(raw: RawStore) -> dict:
    listing = raw.fetch(FOLDER, "listing.html", LISTING_URL, max_age_hours=24, check=lambda data: newest_edition(data.decode()))
    edition = newest_edition(listing.path.read_text(encoding="utf-8"))
    tracks = raw.fetch(FOLDER, edition, LISTING_URL + edition, max_age_hours=24 * 90, check=lambda data: next(parse_hurdat2(data.decode())))
    shapes = raw.fetch(FOLDER, "cb_2021_us_state_5m.zip", STATES_URL, max_age_hours=24 * 365, check=check_zip)
    coasts, states = coast_shapes(shapes.path)

    storms = [s for s in parse_hurdat2(tracks.path.read_text(encoding="utf-8")) if int(s.id[-4:]) >= FIRST_SEASON]
    features = [f for f in (track(s, coasts, states) for s in storms) if f]
    last = max(int(s.id[-4:]) for s in storms)
    return {
        "type": "FeatureCollection",
        "metadata": {
            "title": f"Atlantic storms near the US Gulf and East Coasts, {FIRST_SEASON} to {last}",
            "source": "National Hurricane Center, Atlantic hurricane database (HURDAT2)", "source_url": tracks.url,
            "licence": PUBLIC_DOMAIN_US, "attribution": "National Hurricane Center",
            "source_modified": tracks.last_modified, "retrieved_at": tracks.retrieved_at, "data_class": DataClass.REPORTED.value,
            "first_season": FIRST_SEASON, "last_season": last, "storms": len(features), "storms_checked": len(storms),
            "included_if": (f"Wind of {STORM_KT} knots or more while the centre was within {NEAR_NM} nautical miles of a Gulf or "
                            "Atlantic state. Every track is drawn in full."),
            "notes": [
                f"The source ends with the {last} season. NHC adds each season in the following spring, so later storms are missing here.",
                "NHC corrects these tracks after each storm. They are not what was known at the time.",
                "A track shows where the centre was. Wind, rain and flooding reach much further, and a track says nothing about any refinery.",
            ],
            "land": "US Census Bureau, Cartographic Boundary Files 2021, states at 1:5,000,000", "land_url": STATES_URL,
            "fields": FIELDS, "status_codes": STATUS,
        },
        "features": features,
    }


def main() -> None:
    settings = get_settings()
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, default=settings.geo_dir / "storms.json")
    out = parser.parse_args().out
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    collection = build(RawStore(settings))
    payload = json.dumps(collection, separators=(",", ":")).encode()
    if len(payload) > MAX_BYTES:
        raise SystemExit(f"{len(payload):,} bytes is over the limit of {MAX_BYTES:,}")
    atomic_write_bytes(out, payload)
    write_manifest()
    meta = collection["metadata"]
    print(f"{out}: {meta['storms']} of {meta['storms_checked']} storms, {meta['first_season']} to {meta['last_season']}, {len(payload):,} bytes")


if __name__ == "__main__":
    main()
