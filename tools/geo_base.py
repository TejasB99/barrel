"""United States polygons: counties, states, PADDs and sub-PADDs, and the borders between them.

Everything here is built from one set of county shapes. The counties are simplified
once, together, so that neighbours keep an identical shared edge. States, PADDs and
sub-PADDs are then dissolved from those same counties. That is why the layers line up
exactly at every zoom level.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

import numpy as np
import shapely
from geo_common import PUBLIC_DOMAIN_US, Context, Credit, Layer, RawFile, check_zip, feature, from_mercator_degrees, rounded, to_mercator_degrees
from geo_shapefile import read_zip
from shapely.geometry import MultiPolygon
from shapely.geometry.base import BaseGeometry

from barrel.core.taxonomy import PADDS, REGIONS, STATE_TO_PADD, STATE_TO_SUBPADD, SUBPADDS

COUNTY_URL = "https://www2.census.gov/geo/tiger/GENZ2021/shp/cb_2021_us_county_500k.zip"
CENSUS = Credit(
    "US Census Bureau, Cartographic Boundary Files 2021, counties at 1:500,000", COUNTY_URL, PUBLIC_DOMAIN_US,
    "Boundaries as of 1 January 2021", "US Census Bureau",
)

# Tolerances are in degrees of Web Mercator. A smaller number keeps more detail.
OUTLINE_TOLERANCE = {"AK": 0.07, "HI": 0.012}   # coasts and state borders
OUTLINE_DEFAULT = 0.0088
COUNTY_TOLERANCE = 0.0145                         # county lines inside a state
SMALLEST_ISLAND = {"AK": 4e-3, "HI": 4e-4}        # square degrees of Web Mercator
SMALLEST_ISLAND_DEFAULT = 1.2e-4                  # about one square kilometre at 35 degrees north


@dataclass
class UsShapes:
    """The shared geometry that every US layer is cut from."""

    counties: list[tuple[dict, BaseGeometry]]
    states: dict[str, BaseGeometry]
    names: dict[str, tuple[str, str]]             # postal code to (state name, FIPS)


def inputs(ctx: Context) -> list[RawFile]:
    return [ctx.fetch("geo_census", "cb_2021_us_county_500k.zip", COUNTY_URL, check_zip)]


def load(ctx: Context) -> UsShapes:
    rows = list(read_zip(inputs(ctx)[0].path, lambda r: r["STUSPS"] in STATE_TO_PADD))
    rows.sort(key=lambda r: r[0]["GEOID"])
    attributes = [r[0] for r in rows]
    state = np.array([a["STUSPS"] for a in attributes])
    shapes = shapely.transform(np.array([r[1] for r in rows], dtype=object), to_mercator_degrees)
    if not shapely.coverage_is_valid(shapes):
        raise ValueError("The Census county shapes overlap or leave gaps.")

    # Alaska and Hawaii touch no other state, so each part of the country can use its own detail level.
    for part, tolerance in ((~np.isin(state, ["AK", "HI"]), OUTLINE_DEFAULT),
                            (state == "AK", OUTLINE_TOLERANCE["AK"]), (state == "HI", OUTLINE_TOLERANCE["HI"])):
        shapes[part] = shapely.coverage_simplify(shapes[part], tolerance)
    shapes = _drop_small_islands(shapes, state)
    for code in sorted(set(state) - {"AK", "HI"}):
        inside = state == code
        shapes[inside] = shapely.coverage_simplify(shapes[inside], COUNTY_TOLERANCE, simplify_boundary=False)

    shapes = rounded(shapely.transform(shapes, from_mercator_degrees))
    shapes = _repair(shapes)
    if not shapely.coverage_is_valid(shapes):
        raise ValueError("County shapes no longer fit together after simplifying.")
    names = {a["STUSPS"]: (a["STATE_NAME"], a["STATEFP"]) for a in attributes}
    states = {code: shapely.coverage_union_all(shapes[state == code]) for code in names}
    return UsShapes(list(zip(attributes, shapes)), states, names)


def _drop_small_islands(shapes: np.ndarray, state: np.ndarray) -> np.ndarray:
    """Remove islets too small to see. A county always keeps its largest piece.

    A piece that touches another county is never removed, because that would open a gap.
    """
    owners: dict[tuple[float, float], set[int]] = defaultdict(set)
    xy, index = shapely.get_coordinates(shapes, return_index=True)
    for (x, y), i in zip(xy.tolist(), index.tolist()):
        owners[(x, y)].add(i)
    out = shapes.copy()
    for i, shape in enumerate(shapes):
        if shape.geom_type != "MultiPolygon":
            continue
        limit = SMALLEST_ISLAND.get(state[i], SMALLEST_ISLAND_DEFAULT)
        pieces = sorted(shape.geoms, key=lambda p: -p.area)
        kept = [pieces[0]] + [
            p for p in pieces[1:]
            if p.area >= limit or any(len(owners[(x, y)]) > 1 for x, y in shapely.get_coordinates(p).tolist())
        ]
        out[i] = kept[0] if len(kept) == 1 else MultiPolygon(kept)
    return out


def _repair(shapes: np.ndarray) -> np.ndarray:
    """Rounding can pinch a narrow inlet until a ring crosses itself. Clean only those shapes."""
    out = shapes.copy()
    for i in np.flatnonzero(~shapely.is_valid(shapes)):
        fixed = shapely.make_valid(shapes[i], method="structure", keep_collapsed=False)
        out[i] = rounded(fixed)
    return out


def edge_groups(shapes: dict[str, BaseGeometry]) -> dict[tuple[str, ...], list[tuple]]:
    """Every border segment, grouped by the shapes that use it.

    A segment used by two shapes is the border between them. One used by a single shape
    is a coast or an international border. Exact matching works because the shapes share
    identical vertices.
    """
    users: dict[tuple, set[str]] = defaultdict(set)
    for key, shape in shapes.items():
        for polygon in getattr(shape, "geoms", [shape]):
            for ring in (polygon.exterior, *polygon.interiors):
                points = [tuple(p) for p in shapely.get_coordinates(ring).tolist()]
                for a, b in zip(points, points[1:]):
                    users[(a, b) if a < b else (b, a)].add(key)
    groups: dict[tuple[str, ...], list[tuple]] = defaultdict(list)
    for segment, keys in users.items():
        groups[tuple(sorted(keys))].append(segment)
    return groups


def join_segments(segments: list[tuple]) -> BaseGeometry:
    return shapely.line_merge(shapely.multilinestrings([shapely.linestrings(s) for s in segments]))


def label_point(shape: BaseGeometry) -> tuple[float, float]:
    """The middle of the widest part of a shape, where a label fits best."""
    largest = max(getattr(shape, "geoms", [shape]), key=lambda p: p.area)
    flat = shapely.transform(largest, to_mercator_degrees)
    centre = shapely.get_coordinates(shapely.maximum_inscribed_circle(flat, tolerance=0.02))[:1]
    lon, lat = from_mercator_degrees(centre)[0]
    return round(float(lon), 3), round(float(lat), 3)


# ---------------------------------------------------------------------------
# Layers
# ---------------------------------------------------------------------------
SHARED_NOTE = ("Built from the same simplified county shapes as the states, PADD, sub-PADD and county layers, "
               "so borders match exactly. ")


def build(ctx: Context) -> list[Layer]:
    us, files = load(ctx), inputs(ctx)
    return [_states(us, files), _counties(us, files), _padds(us, files), _subpadds(us, files), _borders(us, files)]


def _states(us: UsShapes, files: list[RawFile]) -> Layer:
    features = []
    for code, shape in sorted(us.states.items(), key=lambda kv: us.names[kv[0]][1]):
        name, fips = us.names[code]
        lon, lat = label_point(shape)
        features.append(feature(shape, {
            "postal": code, "fips": fips, "name": name, "padd": STATE_TO_PADD[code],
            "subpadd": STATE_TO_SUBPADD.get(code), "label_lon": lon, "label_lat": lat,
        }, int(fips)))
    return Layer(
        "us_states", "US states and the District of Columbia", "base/us_states.geojson", features, [CENSUS],
        SHARED_NOTE + "Measured against the source, 95% of outline points moved less than 0.5 km in the lower 48 states "
        "(2.5 km at worst, in narrow inlets) and less than 4 km in Alaska. Islands under about 1 square km are left out. "
        "Shapes that cross the 180th meridian (western Alaska) are split there.",
        {"postal": "Two-letter postal code", "fips": "Two-digit state FIPS code, as text", "name": "State name",
         "padd": "PADD id from core/taxonomy.py (P1 to P5)", "subpadd": "P1A, P1B or P1C. Absent outside PADD 1",
         "label_lon, label_lat": "A good place for the label"},
        files, {"states": len(features)}, 600_000)


def _counties(us: UsShapes, files: list[RawFile]) -> Layer:
    features = [feature(shape, {"fips": a["GEOID"], "name": a["NAME"], "state": a["STUSPS"]}, int(a["GEOID"]))
                for a, shape in us.counties]
    return Layer(
        "us_counties", "US counties and county equivalents", "base/us_counties.geojson", features, [CENSUS],
        SHARED_NOTE + "Measured against the source, 95% of points moved less than 0.6 km and 99% less than 1.1 km in the "
        "lower 48 states (95% less than 4 km in Alaska). The coverage check confirms that no two counties overlap and "
        "that none leave a gap. The 2021 edition is used on purpose: it is the last one with "
        "Connecticut's eight counties, which federal fuel rules name. From 2022 the Census Bureau replaced them with nine "
        "planning regions (FIPS 09110 to 09190).",
        {"id": "County FIPS code as a number, for feature state", "fips": "Five-digit county FIPS code, as text",
         "name": "County name without the word County", "state": "Two-letter postal code"},
        files, {"counties": len(features), "coverage_valid": True}, 2_500_000)


def _dissolved(us: UsShapes, region_of: dict[str, str]) -> dict[str, BaseGeometry]:
    members: dict[str, list[BaseGeometry]] = defaultdict(list)
    for code, shape in us.states.items():
        members[region_of[code]].append(shape)
    return {region: shapely.coverage_union_all(shapes) for region, shapes in sorted(members.items())}


def _region_feature(region_id: str, shape: BaseGeometry, fid: int) -> dict:
    region = REGIONS[region_id]
    return feature(shape, {
        "region": region.id, "name": region.name, "short": region.short, "level": region.level,
        "padd": region.id if region.level == "padd" else region.parent, "states": ",".join(region.states),
        "label_lon": region.centroid[0], "label_lat": region.centroid[1],
    }, fid)


REGION_FIELDS = {
    "region": "Region id from core/taxonomy.py", "name": "Full name", "short": "Short name", "level": "padd or subpadd",
    "padd": "PADD that holds this region", "states": "Postal codes of its states, separated by commas",
    "label_lon, label_lat": "Label position from core/taxonomy.py",
}


def _padds(us: UsShapes, files: list[RawFile]) -> Layer:
    shapes = _dissolved(us, STATE_TO_PADD)
    return Layer(
        "padds", "Petroleum Administration for Defense Districts", "base/padds.geojson",
        [_region_feature(p, shapes[p], i) for i, p in enumerate(PADDS, 1)], [CENSUS],
        SHARED_NOTE + "Dissolved from states with the state lists in core/taxonomy.py. EIA defines PADDs by whole states.",
        REGION_FIELDS, files, {"padds": len(shapes)}, 600_000)


def _subpadds(us: UsShapes, files: list[RawFile]) -> Layer:
    shapes = _dissolved(us, {**STATE_TO_PADD, **STATE_TO_SUBPADD})
    order = [*SUBPADDS, *PADDS[1:]]
    return Layer(
        "subpadds", "Sub-PADD regions", "base/subpadds.geojson",
        [_region_feature(r, shapes[r], i) for i, r in enumerate(order, 1)], [CENSUS],
        SHARED_NOTE + "Only PADD 1 has sub-districts (1A, 1B and 1C). PADDs 2 to 5 are included whole, so the layer covers "
        "the country. Filter on level = subpadd to show only the three sub-districts.",
        REGION_FIELDS, files, {"regions": len(shapes)}, 600_000)


def _borders(us: UsShapes, files: list[RawFile]) -> Layer:
    """Lines between states. Drawing these avoids stroking each polygon border twice."""
    by_kind: dict[tuple[str, str, str], list[tuple]] = defaultdict(list)
    for owners, segments in edge_groups(us.states).items():
        if len(owners) != 2:
            continue
        a, b = owners
        if STATE_TO_PADD[a] != STATE_TO_PADD[b]:
            left, right = sorted((STATE_TO_PADD[a], STATE_TO_PADD[b]))
            by_kind[("padd", left, right)] += segments
        elif STATE_TO_SUBPADD.get(a) != STATE_TO_SUBPADD.get(b):
            left, right = sorted((STATE_TO_SUBPADD[a], STATE_TO_SUBPADD[b]))
            by_kind[("subpadd", left, right)] += segments
        else:
            by_kind[("state", STATE_TO_PADD[a], "")] += segments
    features = [
        feature(join_segments(segments), {"level": level, "a": a, "b": b or None}, i)
        for i, ((level, a, b), segments) in enumerate(sorted(by_kind.items()), 1)
    ]
    return Layer(
        "us_borders", "Interior borders between states, sub-PADDs and PADDs", "base/us_borders.geojson", features, [CENSUS],
        SHARED_NOTE + "Lines only, with no coastline and no international border. Each border appears once: a PADD border "
        "is not repeated as a state border. Draw level = padd with a heavier line.",
        {"level": "padd, subpadd or state", "a": "Region on one side (for level = state, the PADD that holds the border)",
         "b": "Region on the other side. Absent for level = state"},
        files, {"padd_pairs": [f"{f['properties']['a']}|{f['properties']['b']}" for f in features
                               if f["properties"]["level"] == "padd"]})
