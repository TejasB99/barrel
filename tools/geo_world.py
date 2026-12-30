"""Canada, Mexico and the rest of the world: land, coastlines, borders, lakes and rivers.

The United States shapes come from the Census Bureau and everything else comes from
Natural Earth. The two disagree along the land borders by up to about 4 km. This
module trims and extends the Natural Earth shapes until they meet the Census outline,
so the map shows neither gaps nor overlaps.
"""

from __future__ import annotations

from collections import defaultdict

import numpy as np
import shapely
from geo_base import UsShapes, edge_groups, join_segments, label_point, load
from geo_base import inputs as us_inputs
from geo_editions import of_natural_earth
from geo_common import Context, Credit, Layer, RawFile, check_zip, feature, from_mercator_degrees, rounded, to_mercator_degrees
from geo_shapefile import read_zip
from shapely.geometry import MultiPolygon
from shapely.geometry.base import BaseGeometry

BASE_URL = "https://naciscdn.org/naturalearth/"
SOURCES = {                                  # name: (folder, what it holds)
    "ne_10m_admin_1_states_provinces": ("10m/cultural", "states and provinces at 1:10 million"),
    "ne_50m_admin_0_countries_lakes": ("50m/cultural", "countries at 1:50 million"),
    "ne_10m_lakes": ("10m/physical", "lakes at 1:10 million"),
    "ne_10m_lakes_north_america": ("10m/physical", "extra North American lakes at 1:10 million"),
    "ne_10m_rivers_lake_centerlines": ("10m/physical", "rivers at 1:10 million"),
}
NATURAL_EARTH_LICENCE = ("Public domain. Natural Earth's terms say: \"No permission is needed to use Natural Earth. "
                         "Crediting the authors is unnecessary.\"")

# Tolerances are in degrees of Web Mercator, as in geo_base. The world layer uses plain degrees instead:
# Web Mercator would keep far too much detail in the Arctic, where no cargo route goes.
NEIGHBOUR_TOLERANCE = 0.03
ARCTIC_TOLERANCE = 0.12
WORLD_TOLERANCE = 0.08
LAKE_TOLERANCE = 0.012                       # in and around the 48 states
FAR_LAKE_TOLERANCE = 0.04
RIVER_TOLERANCE = 0.012
BORDER_REACH = 0.022                         # half the widest border gap to fill, in degrees
GRID = 1e-4                                  # matches the four decimals used everywhere

ARCTIC = {"CA-NU", "CA-NT", "CA-YT"}
GREAT_LAKES = {                              # Natural Earth's parts, and the lake each belongs to
    "Lake Superior": ("Lake Superior", "Whitefish Bay"),
    "Lake Michigan": ("Lake Michigan",),
    "Lake Huron": ("Lake Huron", "Georgian Bay", "North Channel", "Saginaw Bay", "St. Marys River"),
    "Lake St. Clair": ("Lake Saint Clair",),
    "Lake Erie": ("Lake Erie",),
    "Lake Ontario": ("Lake Ontario",),
}
OTHER_PARTS = {"McLeod Bay": "Great Slave Lake"}   # stored on its own, but part of a larger lake
LOWER_48 = shapely.box(-125, 24, -66, 49.3)


def credit(ctx: Context, *names: str) -> list[Credit]:
    out = []
    for name in names:
        source = file(ctx, name)
        edition = of_natural_earth(source)
        out.append(Credit(f"{edition}, {SOURCES[name][1]}", source.url, NATURAL_EARTH_LICENCE, edition, "Made with Natural Earth"))
    return out


def file(ctx: Context, name: str) -> RawFile:
    return ctx.fetch("geo_natural_earth", f"{name}.zip", f"{BASE_URL}{SOURCES[name][0]}/{name}.zip", check_zip)


def inputs(ctx: Context) -> list[RawFile]:
    return [*us_inputs(ctx), *(file(ctx, name) for name in SOURCES)]


# ---------------------------------------------------------------------------
# Fitting one set of shapes against another
# ---------------------------------------------------------------------------
def fit_against(fixed: BaseGeometry, shapes: np.ndarray, reach: float) -> np.ndarray:
    """Make ``shapes`` meet ``fixed`` along their common border.

    Overlaps are cut away. Slivers of empty space no wider than twice ``reach`` go to
    the neighbour that touches them most. ``fixed`` never changes.
    """
    out = shapes.copy()
    near = np.flatnonzero(shapely.dwithin(shapes, fixed, 2 * reach))
    out[near] = shapely.difference(shapes[near], fixed)
    zone = shapely.buffer(shapely.union_all(out[near]), 6 * reach, quad_segs=2)
    joined = shapely.union_all([shapely.intersection(fixed, zone), *out[near]])
    closed = shapely.buffer(shapely.buffer(joined, reach, join_style="mitre"), -reach, join_style="mitre")
    gaps = shapely.get_parts(shapely.difference(shapely.intersection(closed, zone), joined))
    gaps = gaps[(shapely.distance(gaps, fixed) < 1e-9)]
    given: dict[int, list[BaseGeometry]] = defaultdict(list)
    for gap in gaps:
        touching = near[shapely.distance(out[near], gap) < 1e-9]
        if len(touching):
            shared = shapely.length(shapely.intersection(shapely.boundary(out[touching]), gap.boundary))
            given[int(touching[np.argmax(shared)])].append(gap)
    for i, pieces in given.items():
        out[i] = shapely.union_all([out[i], *pieces])
    return out


def _polygons(shape: BaseGeometry, smallest: float = 0.0, keep_largest: bool = True) -> BaseGeometry:
    """Only the polygon parts, without specks. The largest part always stays."""
    parts = sorted((p for p in shapely.get_parts(shape) if p.geom_type == "Polygon"), key=lambda p: -p.area)
    kept = [p for i, p in enumerate(parts) if p.area >= smallest or (keep_largest and i == 0)]
    return kept[0] if len(kept) == 1 else MultiPolygon(kept)


def _on_grid(shape: BaseGeometry, smallest: float) -> BaseGeometry:
    """Snap to the coordinate grid without breaking the shape, then drop specks."""
    return _polygons(shapely.set_precision(shape, GRID), smallest)


# ---------------------------------------------------------------------------
# Shapes
# ---------------------------------------------------------------------------
def great_lake_parts(ctx: Context) -> dict[str, BaseGeometry]:
    parts = {a["name"]: g for a, g in read_zip(file(ctx, "ne_10m_lakes").path, lambda r: r["scalerank"] <= 3)}
    return {lake: shapely.union_all([parts[p] for p in names]) for lake, names in GREAT_LAKES.items()}


def neighbours(ctx: Context, us: BaseGeometry, lakes: BaseGeometry) -> list[tuple[dict, BaseGeometry]]:
    """Canadian provinces and Mexican states, fitted to the United States outline."""
    rows = [r for r in read_zip(file(ctx, "ne_10m_admin_1_states_provinces").path,
                                lambda r: r["adm0_a3"] in {"CAN", "MEX"} and r["name"])]
    rows.sort(key=lambda r: r[0]["iso_3166_2"])
    codes = np.array([a["iso_3166_2"] for a, _ in rows])
    shapes = shapely.transform(np.array([g for _, g in rows], dtype=object), to_mercator_degrees)
    if not shapely.coverage_is_valid(shapes):
        raise ValueError("The Natural Earth provinces overlap or leave gaps.")
    # The Arctic islands hold most of the detail and matter least here. Their only land border with the
    # south is the 60th parallel, a straight line, so they can be simplified on their own.
    arctic = np.isin(codes, list(ARCTIC))
    shapes[~arctic] = shapely.coverage_simplify(shapes[~arctic], NEIGHBOUR_TOLERANCE)
    shapes[arctic] = shapely.coverage_simplify(shapes[arctic], ARCTIC_TOLERANCE)
    smallest = np.where(arctic, 0.05, 0.004)
    shapes = np.array([_polygons(g, s) for g, s in zip(shapes, smallest)], dtype=object)
    shapes = shapely.transform(shapes, from_mercator_degrees)
    shapes = np.array([_on_grid(shapely.difference(g, lakes) if g.intersects(lakes) else g, 1e-4) for g in shapes], dtype=object)
    shapes = fit_against(us, shapes, BORDER_REACH)
    return [(a, _on_grid(g, 1e-4)) for (a, _), g in zip(rows, shapes)]


def countries(ctx: Context, mexico: BaseGeometry) -> list[tuple[dict, BaseGeometry]]:
    """Every country except Antarctica, in light detail. Central America is fitted to Mexico."""
    rows = [r for r in read_zip(file(ctx, "ne_50m_admin_0_countries_lakes").path, lambda r: r["ADM0_A3"] != "ATA")]
    rows.sort(key=lambda r: r[0]["ADM0_A3"])
    codes = np.array([a["ADM0_A3"] for a, _ in rows])
    source = np.array([g for _, g in rows], dtype=object)
    shapes = shapely.coverage_simplify(source, WORLD_TOLERANCE)
    # Small islands such as Singapore, Bahrain and Curacao matter as ports and already have few points. Keep them whole.
    touching = np.bincount(shapely.STRtree(source).query(source, predicate="intersects")[0]) > 1
    small = ~touching & (shapely.area(source) < 1.0)
    shapes[small] = source[small]
    shapes = rounded(np.array([_polygons(g, 0.02) for g in shapes], dtype=object), 3)
    shapes = np.array([g if g.is_valid else _on_grid(shapely.make_valid(g), 0) for g in shapes], dtype=object)
    south = np.isin(codes, ["GTM", "BLZ"])
    shapes[south] = [_on_grid(g, 1e-4) for g in fit_against(mexico, shapes[south], 0.06)]
    return [(a, g) for (a, _), g in zip(rows, shapes)]


def lines_between(shape: BaseGeometry, other: BaseGeometry, width: float = 3 * GRID) -> BaseGeometry:
    """The part of one outline that runs along another shape."""
    return shapely.line_merge(shapely.intersection(shape.boundary, shapely.buffer(other, width, quad_segs=1)))


def _long_enough(line: BaseGeometry, shortest: float) -> BaseGeometry:
    parts = [p for p in shapely.get_parts(shapely.line_merge(line)) if p.geom_type == "LineString" and p.length >= shortest]
    return shapely.multilinestrings(parts)


# ---------------------------------------------------------------------------
# Layers
# ---------------------------------------------------------------------------
def build(ctx: Context) -> list[Layer]:
    us: UsShapes = load(ctx)
    us_land = shapely.union_all(list(us.states.values()))
    lake_parts = great_lake_parts(ctx)
    near = neighbours(ctx, us_land, shapely.union_all(list(lake_parts.values())))
    canada = shapely.union_all([g for a, g in near if a["adm0_a3"] == "CAN"], grid_size=GRID)
    mexico = shapely.union_all([g for a, g in near if a["adm0_a3"] == "MEX"], grid_size=GRID)
    world = countries(ctx, mexico)
    mainland = shapely.union_all([us_land, canada, mexico], grid_size=GRID)
    lakes = _great_lakes(lake_parts, mainland)
    return [
        _neighbour_layer(ctx, near),
        _world_layer(ctx, world),
        _coastline(ctx, mainland, world, shapely.union_all(list(lakes.values()))),
        _borders(ctx, us_land, canada, mexico, near, world),
        _lakes(ctx, lakes),
        _rivers(ctx, shapely.buffer(mainland, 0.01, quad_segs=1)),
    ]


FIT_NOTE = "Trimmed and extended by up to 4 km so that it meets the Census outline of the United States without gaps. "


def _neighbour_layer(ctx: Context, near: list[tuple[dict, BaseGeometry]]) -> Layer:
    features = []
    for i, (a, shape) in enumerate(near, 1):
        lon, lat = label_point(shape)
        code, name = a["iso_3166_2"], a["name"]
        if code == "MX-DIF":                  # renamed in 2016; Natural Earth still has the old name and code
            code, name = "MX-CMX", "Ciudad de México"
        features.append(feature(shape, {"code": code, "name": name, "country": a["adm0_a3"], "label_lon": lon, "label_lat": lat}, i))
    return Layer(
        "neighbors", "Canadian provinces and Mexican states", "base/neighbors.geojson", features,
        credit(ctx, "ne_10m_admin_1_states_provinces"),
        FIT_NOTE + "Drawn from 1:10 million data and simplified to light detail, more so in the Arctic. The Great Lakes are "
        "left open; other lakes are in the lakes layer.",
        {"code": "ISO 3166-2 code, for example CA-AB", "name": "Local name", "country": "CAN or MEX",
         "label_lon, label_lat": "A good place for the label"},
        [file(ctx, "ne_10m_admin_1_states_provinces")],
        {"provinces": sum(a["adm0_a3"] == "CAN" for a, _ in near), "mexican_states": sum(a["adm0_a3"] == "MEX" for a, _ in near)},
        600_000)


DETAILED = {"USA", "CAN", "MEX"}


def _world_layer(ctx: Context, world: list[tuple[dict, BaseGeometry]]) -> Layer:
    features = [
        feature(shape, {
            "name": a["NAME_EN"], "iso_a2": a["ISO_A2_EH"].replace("-99", ""), "iso_a3": a["ISO_A3_EH"].replace("-99", ""),
            "continent": a["CONTINENT"], "detailed": a["ADM0_A3"] in DETAILED, "label_rank": a["LABELRANK"],
            "label_lon": round(a["LABEL_X"], 3), "label_lat": round(a["LABEL_Y"], 3),
        }, i)
        for i, (a, shape) in enumerate(world, 1)
    ]
    return Layer(
        "world_land", "World countries for low zoom", "base/world_land.geojson", features, credit(ctx, "ne_50m_admin_0_countries_lakes"),
        "Light detail from 1:50 million data, meant for zoom 0 to 5. It covers every country except Antarctica. The United "
        "States, Canada and Mexico carry detailed = true: hide them (filter on detailed = false) wherever the us_states and "
        "neighbors layers are drawn. Guatemala and Belize are fitted to the border of the neighbors layer.",
        {"name": "English name", "iso_a2": "ISO 3166-1 two-letter code", "iso_a3": "ISO 3166-1 three-letter code",
         "continent": "Continent", "detailed": "true where us_states and neighbors draw the country in more detail",
         "label_rank": "2 for the largest countries, up to 7 or more for the smallest", "label_lon, label_lat": "Label position"},
        [file(ctx, "ne_50m_admin_0_countries_lakes")], {"countries": len(features)}, 700_000)


def _coastline(ctx: Context, mainland: BaseGeometry, world: list[tuple[dict, BaseGeometry]], lakes: BaseGeometry) -> Layer:
    """Shorelines only. Stroking the polygons instead would also draw every border."""
    others = shapely.union_all([g for a, g in world if a["ADM0_A3"] in {"GTM", "BLZ"}])
    not_shore = shapely.union_all([shapely.buffer(others, 3 * GRID, quad_segs=1), shapely.box(-180.1, 40, -179.999, 75),
                                   shapely.box(179.999, 40, 180.1, 75)])
    solid = _polygons(shapely.polygons([p.exterior for p in shapely.get_parts(mainland)]), 0)
    holes = [r for p in shapely.get_parts(mainland) for r in p.interiors if shapely.polygons(r).area > 1e-3]
    shore = shapely.union_all([solid.boundary, *holes])
    lake_zone = shapely.buffer(lakes, 3 * GRID, quad_segs=1)
    sea = _long_enough(shapely.difference(shapely.difference(shore, not_shore), lake_zone), 0.01)
    lake = _long_enough(shapely.intersection(shore, lake_zone), 0.01)

    plain = {a["ADM0_A3"]: g for a, g in world if a["ADM0_A3"] not in DETAILED}
    single = [s for owners, segments in edge_groups(plain).items() if len(owners) == 1 for s in segments
              if not (abs(s[0][0]) == 180 and abs(s[1][0]) == 180)]
    far = shapely.difference(join_segments(single), shapely.buffer(mainland, 3 * GRID, quad_segs=1))
    features = [
        feature(rounded(sea), {"area": "north_america", "kind": "sea"}, 1),
        feature(rounded(lake), {"area": "north_america", "kind": "great_lakes"}, 2),
        feature(rounded(_long_enough(far, 0.01), 3), {"area": "world", "kind": "sea"}, 3),
    ]
    return Layer(
        "coastline", "Coastlines and Great Lakes shorelines", "base/coastline.geojson", features,
        [*_us_credit(), *credit(ctx, "ne_10m_admin_1_states_provinces", "ne_50m_admin_0_countries_lakes")],
        "The outer edge of the land layers, without any land border. In the United States it follows the Census shoreline. "
        "The coast of the 48 states lies within 0.5 km of the source at 95% of points. Elsewhere it has light detail. "
        "Shores of large lakes outside North America, such as the Caspian Sea, are included with kind = sea.",
        {"area": "north_america (detailed) or world (light detail)", "kind": "sea or great_lakes"},
        inputs(ctx)[:3], {}, 900_000)


def _us_credit() -> list[Credit]:
    from geo_base import CENSUS

    return [CENSUS]


def _borders(ctx: Context, us: BaseGeometry, canada: BaseGeometry, mexico: BaseGeometry,
             near: list[tuple[dict, BaseGeometry]], world: list[tuple[dict, BaseGeometry]]) -> Layer:
    rows: list[tuple[BaseGeometry, dict]] = [
        (_long_enough(lines_between(us, canada), 0.02), {"level": "country", "area": "north_america", "a": "CAN", "b": "USA"}),
        (_long_enough(lines_between(us, mexico), 0.02), {"level": "country", "area": "north_america", "a": "MEX", "b": "USA"}),
    ]
    south = shapely.union_all([g for a, g in world if a["ADM0_A3"] in {"GTM", "BLZ"}])
    rows.append((_long_enough(lines_between(mexico, south), 0.02), {"level": "country", "area": "north_america", "a": "MEX"}))
    for country in ("CAN", "MEX"):
        shapes = {a["iso_3166_2"]: g for a, g in near if a["adm0_a3"] == country}
        shared = join_segments([s for owners, segments in edge_groups(shapes).items() if len(owners) > 1 for s in segments])
        if country == "CAN":                  # the Arctic was simplified apart, so its southern border needs its own search
            north = shapely.union_all([g for code, g in shapes.items() if code in ARCTIC])
            south_of_60 = shapely.union_all([g for code, g in shapes.items() if code not in ARCTIC])
            shared = shapely.line_merge(shapely.union_all([shared, _long_enough(lines_between(north, south_of_60), 0.02)]))
        rows.append((shared, {"level": "province", "area": "north_america", "a": country}))
    plain = {a["ADM0_A3"]: g for a, g in world if a["ADM0_A3"] not in DETAILED}
    shared = [s for owners, segments in edge_groups(plain).items() if len(owners) > 1 for s in segments]
    rows.append((join_segments(shared), {"level": "country", "area": "world"}))
    return Layer(
        "world_borders", "Country borders, Canadian province borders and Mexican state borders", "base/world_borders.geojson",
        [feature(rounded(g), p, i) for i, (g, p) in enumerate(rows, 1)],
        [*_us_credit(), *credit(ctx, "ne_10m_admin_1_states_provinces", "ne_50m_admin_0_countries_lakes")],
        "Lines only, with no coastline. The border of the United States follows the Census shapes, so it matches us_states. "
        "Natural Earth shows borders as they are controlled in practice; it does not take sides in disputes.",
        {"level": "country or province", "area": "north_america or world", "a, b": "ISO codes of the countries, where there are only one or two"},
        inputs(ctx)[:3], {}, 500_000)


def _great_lakes(parts: dict[str, BaseGeometry], land: BaseGeometry) -> dict[str, BaseGeometry]:
    """The water that the land shapes leave open, divided among the lakes. This makes lake and shore match exactly."""
    out: dict[str, BaseGeometry] = {}
    for name, lake in parts.items():
        others = shapely.union_all([g for other, g in parts.items() if other != name] + list(out.values()))
        water = shapely.difference(shapely.difference(shapely.buffer(lake, 0.05, quad_segs=2), land), others)
        pieces = [p for p in shapely.get_parts(water) if p.geom_type == "Polygon" and shapely.intersection(p, lake).area > 0.3 * p.area]
        out[name] = _on_grid(shapely.union_all(pieces), 1e-3)
    return out


def _maplibre_zoom(value: float | None) -> float:
    """Natural Earth gives zoom levels for 256-pixel tiles. MapLibre counts from 512-pixel tiles, one level less."""
    return max(0.0, round((value if value is not None else 6.0) - 1, 1))


def _lakes(ctx: Context, great: dict[str, BaseGeometry]) -> Layer:
    rows: list[tuple[dict, BaseGeometry]] = [
        ({"name": name, "kind": "great_lake", "rank": 0, "min_zoom": 0.0}, g) for name, g in great.items()]
    done = {p for names in GREAT_LAKES.values() for p in names}
    whole = shapely.box(-170, 14, -52, 75)
    found: dict[object, tuple[dict, BaseGeometry]] = {}
    for name, smallest in (("ne_10m_lakes", 0.3), ("ne_10m_lakes_north_america", 1.0)):
        for a, g in read_zip(file(ctx, name).path):
            if a["name"] in done or not whole.contains(g):
                continue
            flat = shapely.transform(g, to_mercator_degrees)
            if flat.area < (0.015 if LOWER_48.contains(g) else smallest):
                continue
            key = OTHER_PARTS.get(a["name"], a["name"]) or a["ne_id"]
            if key in found and (a["name"] in OTHER_PARTS or found[key][0]["name"] in OTHER_PARTS):
                found[key] = (a if a["name"] == key else found[key][0], shapely.union(found[key][1], flat))
            else:
                found[key if key not in found else a["ne_id"]] = (a, flat)
    shapes = np.array([g for _, g in found.values()], dtype=object)
    home = shapely.intersects(shapely.transform(shapes, from_mercator_degrees), LOWER_48)
    shapes[home] = shapely.coverage_simplify(shapes[home], LAKE_TOLERANCE)
    shapes[~home] = shapely.coverage_simplify(shapes[~home], FAR_LAKE_TOLERANCE)
    for (a, _), shape in zip(found.values(), shapely.transform(shapes, from_mercator_degrees)):
        kind = "reservoir" if a["featurecla"] == "Reservoir" else "lake"
        rows.append(({"name": a["name"], "kind": kind, "rank": int(a["scalerank"]), "min_zoom": _maplibre_zoom(a["min_zoom"])},
                     _on_grid(shape, 1e-4)))
    features = []
    for i, (properties, shape) in enumerate(sorted(rows, key=lambda r: (r[0]["rank"], -r[1].area)), 1):
        lon, lat = label_point(shape)
        features.append(feature(shape, {**properties, "label_lon": lon, "label_lat": lat}, i))
    return Layer(
        "lakes", "Large lakes in North America", "base/lakes.geojson", features,
        credit(ctx, "ne_10m_lakes", "ne_10m_lakes_north_america"),
        "Draw above the land. The Great Lakes fill exactly the water that the state and province shapes leave open, so their "
        "edge matches the shoreline. Do not stroke them (kind = great_lake): the coastline layer has their shores, and a stroke "
        "would also cross the straits that join them. Other lakes come from 1:10 million data and may sit up to 2 km off.",
        {"name": "Name, where Natural Earth has one", "kind": "great_lake, lake or reservoir", "rank": "0 is the most important",
         "min_zoom": "Suggested first MapLibre zoom level", "label_lon, label_lat": "A good place for the label"},
        [file(ctx, "ne_10m_lakes"), file(ctx, "ne_10m_lakes_north_america")], {"lakes": len(features)}, 400_000)


def _rivers(ctx: Context, land: BaseGeometry) -> Layer:
    groups: dict[tuple, list[BaseGeometry]] = defaultdict(list)
    zoom: dict[tuple, float] = {}
    for a, g in read_zip(file(ctx, "ne_10m_rivers_lake_centerlines").path,
                         lambda r: r["featurecla"] == "River" and r["scalerank"] <= 9):
        if not g.intersects(shapely.box(*land.bounds)):
            continue
        # Simplify each source line before joining, so rivers still meet where they join.
        g = shapely.transform(shapely.simplify(shapely.transform(g, to_mercator_degrees), RIVER_TOLERANCE), from_mercator_degrees)
        g = shapely.intersection(g, land)
        if g.is_empty:
            continue
        key = (int(a["scalerank"]), a["name"])
        groups[key] += [p for p in shapely.get_parts(g) if p.geom_type == "LineString"]
        zoom[key] = min(zoom.get(key, 99.0), _maplibre_zoom(a["min_zoom"]))
    features = [
        feature(rounded(shapely.line_merge(shapely.multilinestrings(lines))), {"name": name, "rank": rank, "min_zoom": zoom[(rank, name)]}, i)
        for i, ((rank, name), lines) in enumerate(sorted(groups.items()), 1)
    ]
    return Layer(
        "rivers", "Major rivers in the United States, Canada and Mexico", "base/rivers.geojson", features, credit(ctx, "ne_10m_rivers_lake_centerlines"),
        "Background rivers from 1:10 million data, within about 2 km of their true course. For commercial shipping routes use the "
        "waterways layer.",
        {"name": "River name", "rank": "0 is the most important", "min_zoom": "Suggested first MapLibre zoom level"},
        [file(ctx, "ne_10m_rivers_lake_centerlines")], {"rivers": len(features)}, 500_000)
