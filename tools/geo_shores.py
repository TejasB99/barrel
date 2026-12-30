"""Fine shores for close views: harbours, channels and islands.

The shapes in ``base/`` serve the whole country, so their shores have one point every two or three kilometres. Close to a
harbour that is too few. This step keeps the land at about 60 metres, cut into squares of the map plane: every square with
a coast, and every inland square with a petroleum dock. The browser reads the file when a reader comes close, and prepares
only the squares in view.

The Census draws its county shapes across every river and inner bay: they have no Newark Bay and no Houston Ship Channel.
Around petroleum docks this step therefore cuts out the water of the Census area hydrography, county by county.

The usual rivers are lines up to about two kilometres beside their true course. Next to the true banks they would look like a
second river. So this file brings its own copy of them, which ends where the wide water begins.

The region of each piece of land comes from the state shapes of ``base/``. Borders between regions therefore stay exactly
where every other layer draws them.

``shores.bin`` is little-endian. Five u32: a mark, the version, the size of a square in km, steps per km, the number of
squares. Then four u32 for each square: column, row, start and length of its part, counted in u16. Then the parts. A part
holds the number of polygons, and for each polygon its region (1 to 7, see ``REGIONS``) and its number of rings, and for
each ring its number of points and the points. A point is its distance in x and y from the point before, in steps; a ring
starts from the middle of the square. Small numbers pack well. A distance d is stored as 2d, or as -2d - 1 below zero, and
then moved up by one bit. The lowest bit of x is 1 when the edge from this point to the next is a shore, and the lowest bit
of y when that shore is the bank of a river or an inner harbour. Rings are open: the first point is not repeated.

After the polygons of a part come its rivers: their number, and for each its rank (1 is the Mississippi, 9 the smallest), its
number of points and the points in the same form, with 0 in both lowest bits.
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from functools import lru_cache
from pathlib import Path

import numpy as np
import shapely
from geo_base import CENSUS, inputs
from geo_common import GEO_DIR, PUBLIC_DOMAIN_US, Context, Credit, RawFile, atomic_write_bytes, check_zip, manifest_entry
from geo_shapefile import read_zip
from geo_world import credit, file
from shapely.geometry.base import BaseGeometry

from barrel.core.taxonomy import STATE_TO_PADD, STATE_TO_SUBPADD

sys.path.insert(0, str(Path(__file__).resolve().parent / "hexworld"))
from geo import EXTENT, LOWER_48, project  # noqa: E402

WATER_URL = "https://www2.census.gov/geo/tiger/TIGER2021/AREAWATER/tl_2021_{fips}_areawater.zip"
WATER = Credit(
    "US Census Bureau, TIGER/Line Shapefiles 2021, area hydrography by county", "https://www2.census.gov/geo/tiger/TIGER2021/AREAWATER/", PUBLIC_DOMAIN_US,
    "Boundaries as of 1 January 2021", "US Census Bureau",
)
PAUSE = 0.7                                       # seconds between two downloads. The server turns away a program that asks faster
NAME = "base/shores.bin"
MARK, VERSION = 0x524F4853, 4                      # the browser refuses a file with another version
SQUARE = 160                                      # km
STEPS = 200                                       # per km, so one step is 5 metres
FARTHEST = SQUARE * STEPS // 2                    # steps between two points, or the distance would not fit into 16 bits
TOLERANCE = 0.06                                  # km. Bends of the shore smaller than this disappear
#: Narrowest water in km, and smallest island in square km. On screen the two banks of anything narrower would run into one
#: line. The marshes of Louisiana are so broken that their shores would be noise, so there the next rule applies.
RULES = ((0.08, 0.03), (0.2, 0.15), (0.45, 1.2))
MOST_POINTS = 14_000                              # in one square, before the next rule applies
POND = 1                                          # square km. Smaller waters are left out, unless they belong to a larger one
#: Square km from which a piece of water counts, by the kind that the Census gives it: rivers and canals, bays and the open sea.
#: Lakes count from 3 square km. Without this rule the marshes of Louisiana alone would bring a thousand ponds.
WATERS = {"H3010": 0.02, "H3013": 0.02, "H3020": 0.02, "H2051": 0.25, "H2053": 0.25}
LAKE = 3
HARBOUR = 3                                       # km. Counties this close to a petroleum dock have their water cut out
SHARED = 0.3                                      # km. So do their neighbours, if this much of the common border runs through wide water
MARGIN = 6                                        # km around a square, so that neighbours simplify a shore alike where they meet
NEAR = 1.6                                        # km. Our two sets of shapes differ by less than this along a land border
SEA = 0.15                                        # km. A shore this close to the outline of the counties faces the sea or a Great Lake
RIVER_STEP = 0.25                                 # km between two points at which a river is compared with the true water
BESIDE = 2.5                                      # km. The usual rivers lie up to about this far from their true course
BEND = 5.5                                        # km. In narrow bends they cut the corner and lie farther off
ALONG = 6                                         # km. A river beside wide water for this long is that water. A shorter meeting is a mouth
TOUCH = 0.15                                      # km. A river this close to the water has reached it
STUMP = 1                                         # km. Shorter remains of a river are left out
CRACK = 0.02                                      # km. Fine land and the usual shape of Mexico or Canada meet only to within some metres. That gap is no water
REGIONS = ("P1A", "P1B", "P1C", "P2", "P3", "P4", "P5")      # the order of FINEST in frontend/src/map/flat/regions.ts
MOST_BYTES = 2_600_000
WORLD = ("ne_10m_lakes", "ne_10m_rivers_lake_centerlines")   # Natural Earth, the source of the usual lakes and rivers


def to_plane(shape: BaseGeometry, abroad: bool = False) -> BaseGeometry:
    place = LOWER_48 if abroad else project
    return shapely.transform(shape, lambda xy: np.column_stack(place(xy[:, 0], xy[:, 1])))


def read_shapes(name: str, abroad: bool = False) -> list[tuple[dict, BaseGeometry]]:
    features = json.loads((GEO_DIR / name).read_text(encoding="utf-8"))["features"]
    return [(f["properties"], to_plane(shapely.from_geojson(json.dumps(f["geometry"])), abroad)) for f in features]


def region_of(state: str) -> str:
    return STATE_TO_SUBPADD.get(state) or STATE_TO_PADD[state]


def square(col: int, row: int) -> tuple[float, float, float, float]:
    x, y = EXTENT.x0 + col * SQUARE, EXTENT.y0 + row * SQUARE
    return x, y, x + SQUARE, y + SQUARE


def polygons(shape: BaseGeometry) -> list[BaseGeometry]:
    return [p for p in shapely.get_parts(shape) if p.geom_type == "Polygon" and not p.is_empty]


def clean(shape: BaseGeometry, smallest: float) -> BaseGeometry:
    """Without islands and ponds that nobody could see."""
    kept = [shapely.Polygon(p.exterior, [h for h in p.interiors if shapely.Polygon(h).area >= POND]) for p in polygons(shape) if p.area >= smallest]
    return shapely.union_all(kept)


def calm(water: BaseGeometry, narrow: float) -> BaseGeometry:
    """Water without its creeks and slips, and without piers and strips of marsh. Channels stay as they are.

    It is grown, shrunk by twice as much and grown again. Growing closes narrow land, shrinking removes narrow water.
    """
    half = narrow / 2
    plain = water.buffer(half, quad_segs=2).buffer(-narrow, quad_segs=2).buffer(half, quad_segs=2)
    kept = [p for p in polygons(plain) if p.area >= POND]
    return shapely.coverage_simplify([shapely.union_all(kept)], TOLERANCE)[0] if kept else shapely.Polygon()


def is_wide(row: dict) -> bool:
    return (row["AWATER"] or 0) / 1e6 >= WATERS.get(row["MTFCC"], LAKE)


class Harbours:
    """The water around petroleum docks. It reads a county when a square needs it and keeps the last few."""

    def __init__(self, ctx: Context, counties: list[tuple[str, BaseGeometry]]) -> None:
        docks = shapely.STRtree([shape for _, shape in read_shapes("water/petroleum_docks.geojson")])

        def fetch(fips: str) -> RawFile:
            file = ctx.fetch("geo_tiger", f"tl_2021_{fips}_areawater.zip", WATER_URL.format(fips=fips), check_zip)
            if file.changed:
                time.sleep(PAUSE)
            return file

        shapes, everywhere = dict(counties), shapely.STRtree([county for _, county in counties])
        self.files = {fips: fetch(fips) for fips, county in counties if len(docks.query(county, predicate="dwithin", distance=HARBOUR))}
        for fips in list(self.files):
            for other in self.sharers(fips, shapes[fips], [counties[i] for i in everywhere.query(shapes[fips], predicate="dwithin", distance=0.1)]):
                self.files[other] = fetch(other)
        self.fips = list(self.files)
        self.tree = shapely.STRtree([shapes[fips] for fips in self.fips])

    def sharers(self, fips: str, county: BaseGeometry, around: list[tuple[str, BaseGeometry]]) -> list[str]:
        """Neighbours that share a wide piece of water with a county. Without them a bay would end at a county line."""
        wide = shapely.STRtree([to_plane(shape) for _, shape in read_zip(self.files[fips].path, lambda row: is_wide(row) and row["AWATER"] >= POND * 1e6)])
        found = []
        for other, shape in around:
            if other in self.files:
                continue
            line = shapely.intersection(shapely.boundary(shape), county.buffer(0.15))
            touching = wide.geometries[wide.query(line, predicate="dwithin", distance=0.1)]
            if sum(shapely.length(shapely.intersection(line, water.buffer(0.05))) for water in touching) > SHARED:
                found.append(other)
        return found

    @lru_cache(maxsize=16)
    def county(self, fips: str) -> np.ndarray:
        return np.array([to_plane(shape) for _, shape in read_zip(self.files[fips].path, is_wide)], dtype=object)

    def touches(self, box: BaseGeometry) -> bool:
        return len(self.tree.query(box, predicate="intersects")) > 0

    def around(self, box: BaseGeometry) -> BaseGeometry:
        """All water in a box, joined. The Census cuts one river into many pieces, and only together they show how large it is."""
        shapes = [shape for i in sorted(self.tree.query(box, predicate="intersects")) for shape in self.county(self.fips[i])]
        shapes = np.array([shape for shape in shapes if shape.intersects(box)], dtype=object)
        if not len(shapes):
            return shapely.Polygon()
        # The pieces share their points along common edges, across counties too. So they are simplified together, and joining them is quick.
        shapes = shapely.coverage_simplify(shapes, TOLERANCE)
        try:
            joined = shapely.coverage_union_all(shapes)
        except shapely.errors.GEOSException:       # A few counties disagree about an edge between them.
            joined = shapely.union_all(shapes)
        return shapely.union_all([p for p in polygons(joined) if p.area >= POND])


def by_region(land: BaseGeometry, regions: dict[str, BaseGeometry]) -> dict[str, BaseGeometry]:
    """Cut fine land along the borders that the other layers draw. What reaches beyond them belongs to the nearest region."""
    parts = {r: [shapely.intersection(land, shape)] for r, shape in regions.items() if shapely.intersects(land, shape)}
    if not parts:
        return {}
    for piece in polygons(shapely.difference(land, shapely.union_all([regions[r] for r in parts]))):
        parts[min(parts, key=lambda r: shapely.distance(regions[r], piece))].append(piece)
    return {r: shapely.set_precision(shapely.union_all(p), 1 / STEPS) for r, p in parts.items()}


def rounded(line: np.ndarray, rounds: int = 2) -> np.ndarray:
    """Cut every corner twice, as the map does with the same lines. A river then goes on into the next square without a step."""
    for _ in range(rounds if len(line) > 2 else 0):
        a, b = line[:-1], line[1:]
        cut = np.stack([0.75 * a + 0.25 * b, 0.25 * a + 0.75 * b], axis=1).reshape(-1, 2)
        line = np.vstack([line[:1], cut[1:-1], line[-1:]])
    return line


def runs(flags: np.ndarray) -> list[tuple[int, int]]:
    """The first and the last place of every row of true values."""
    turns = np.flatnonzero(np.diff(np.concatenate([[0], flags.astype(int), [0]])))
    return list(zip(turns[::2].tolist(), (turns[1::2] - 1).tolist()))


def spread(xy: np.ndarray) -> float:
    return float(np.hypot(*np.ptp(xy, axis=0)))


def mouth(far: np.ndarray) -> int | None:
    """Where the end of a river meets water: at the first touch, or else at the point closest to it. None when it ends on land."""
    near = runs(far < BESIDE)
    if not near or near[-1][1] < len(far) - 1:
        return None
    last = far[near[-1][0]:]
    touches = np.flatnonzero(last < TOUCH)
    return near[-1][0] + int(touches[0] if len(touches) else last.argmin())


class Water:
    """The wide water of all squares, in small pieces, so that the nearest one is found quickly."""

    def __init__(self, waters: list[tuple[tuple[float, float, float, float], BaseGeometry]]) -> None:
        side, pieces = SQUARE / 4, []
        for (x0, y0, *_), water in waters:
            x, y = (at.ravel() for at in np.meshgrid(x0 + side * np.arange(4), y0 + side * np.arange(4)))
            pieces += [p for part in shapely.intersection(water, shapely.box(x, y, x + side, y + side)) for p in polygons(part)]
        self.pieces = np.array(pieces, dtype=object)
        self.tree = shapely.STRtree(self.pieces)
        a, b = self.tree.query(self.pieces, predicate="intersects")
        a, b = a[a < b], b[a < b]
        hang = shapely.length(shapely.intersection(self.pieces[a], self.pieces[b])) > 0      # Pieces that share an edge, and not only a corner.
        self.body = groups(len(pieces), a[hang], b[hang])

    def beside(self, xy: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """For each point: the distance to the nearest water, the point of its bank, and which water it is."""
        far, bank, body = np.full(len(xy), np.inf), xy.copy(), np.full(len(xy), -1)
        (here, found), away = self.tree.query_nearest(shapely.points(xy), max_distance=BEND, return_distance=True, all_matches=False)
        far[here], body[here] = away, self.body[found]
        bank[here] = shapely.get_coordinates(shapely.shortest_line(shapely.points(xy[here]), self.pieces[found]))[1::2]
        return far, bank, body

    def without(self, line: BaseGeometry) -> list[BaseGeometry]:
        """What is left of a line on dry land."""
        if line.length < STUMP:
            return []
        crossed = self.pieces[self.tree.query(line, predicate="intersects")]
        return [p for p in shapely.get_parts(shapely.difference(line, shapely.union_all(crossed))) if p.length >= STUMP]


def groups(count: int, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """The group of each piece, when piece ``a[i]`` hangs together with piece ``b[i]``."""
    group = np.arange(count)
    while (group[a] != group[b]).any():
        lowest = np.minimum(group[a], group[b])
        np.minimum.at(group, group[a], lowest)
        np.minimum.at(group, group[b], lowest)
        group = group[group]
    return group


def beyond_water(river: np.ndarray, water: Water) -> list[BaseGeometry]:
    """The parts of a river that no wide water shows. Each part ends at the bank where it meets such water."""
    xy = shapely.get_coordinates(shapely.segmentize(shapely.LineString(river), RIVER_STEP))
    far, bank, body = water.beside(xy)
    shown: list[list[int]] = []
    for i, j in runs(far < BEND):
        near = np.where(far[i:j + 1] < BESIDE, body[i:j + 1], -1)
        for one in np.unique(near[near >= 0]):
            here = i + np.flatnonzero(near == one)
            along = spread(xy[here])
            # The bank of the same river goes along with the line. The shore of a lake near by stays where it is.
            if along >= ALONG and spread(bank[here]) > 0.6 * along and len(here) > 0.5 * (here[-1] - here[0]):
                shown.append([int(here[0]), int(here[-1])])
    parts, last = [], len(xy) - 1
    a, start = 0, None                                 # The next part begins here, and the bank that it comes from.
    for i, j in [*sorted(shown), [last + 1, last + 1]]:
        if i > a:
            parts += water.without(shapely.LineString(ended(xy[a:i], far[a:i], bank[a:i], start, bank[i] if i <= last else None)))
        if j >= a:
            a, start = j + 1, bank[j] if j <= last else None
    return parts


def ended(xy: np.ndarray, far: np.ndarray, bank: np.ndarray, start: np.ndarray | None, end: np.ndarray | None) -> np.ndarray:
    """A part of a river with the points of the banks where it starts and ends. An open end close to water is led to it."""
    a, b = 0, len(xy)
    if end is None and (k := mouth(far)) is not None:
        b, end = k + 1, bank[k]
    if start is None and (k := mouth(far[:b][::-1])) is not None:
        a, start = b - 1 - k, bank[b - 1 - k]
    return np.vstack([part for part in (start, xy[a:b], end) if part is not None])


class Rivers:
    """The rivers of the whole country, without the stretches that the fine land shows as water."""

    def __init__(self, lands: dict[tuple[int, int], BaseGeometry], abroad: BaseGeometry) -> None:
        boxes, abroad = {place: shapely.box(*square(*place)) for place in lands}, abroad.buffer(CRACK, quad_segs=2)
        water = Water([(square(*place), shapely.difference(boxes[place], shapely.union(land, shapely.intersection(abroad, boxes[place])))) for place, land in lands.items()])
        squares = shapely.STRtree(list(boxes.values()))
        self.ranks, lines = [], []
        for fields, river in read_shapes("base/rivers.geojson", abroad=True):
            for line in shapely.get_parts(river):
                if line.length and len(squares.query(line, predicate="intersects")):
                    for part in beyond_water(rounded(shapely.get_coordinates(line)), water):
                        self.ranks.append(fields["rank"])
                        lines.append(part)
        self.tree = shapely.STRtree(lines)

    def packed(self, col: int, row: int) -> np.ndarray:
        """The rivers of one square as numbers."""
        box, corner, out, count = square(col, row), square(col, row)[:2], [], 0
        for i in sorted(self.tree.query(shapely.box(*box), predicate="intersects").tolist()):
            for piece in shapely.get_parts(shapely.clip_by_rect(self.tree.geometries[i], *box)):
                if piece.geom_type == "LineString" and piece.length > TOUCH:
                    xy = in_reach(np.rint((shapely.get_coordinates(shapely.simplify(piece, 2 * TOLERANCE)) - corner) * STEPS).astype(int), is_ring=False)
                    out += [self.ranks[i], len(xy), *(in_steps(xy) << 1).ravel().tolist()]
                    count += 1
        return np.array([count, *out], dtype="<u2")


def in_steps(xy: np.ndarray) -> np.ndarray:
    """Points as steps from one to the next, and the first from the middle of the square. No number has a sign."""
    away = np.diff(xy, axis=0, prepend=[[SQUARE * STEPS // 2] * 2])
    return np.where(away < 0, -2 * away - 1, 2 * away)


def in_reach(xy: np.ndarray, is_ring: bool = True) -> np.ndarray:
    """Extra points on edges that are too long for the file. Two neighbours cut a common edge alike. Rings do not repeat their first point."""
    out: list[np.ndarray] = []
    for a, b in zip(xy, np.vstack([xy[1:], xy[:1] if is_ring else xy[-1:]])):
        out.append(a)
        if np.abs(b - a).max() > FARTHEST:
            out.append((a + b) // 2)
    return np.array(out)


def packed(parts: dict[str, BaseGeometry], corner: tuple[float, float], border: BaseGeometry, outline: BaseGeometry) -> np.ndarray | None:
    """One square as numbers, or None when no shore runs through it. ``outline`` is the coast of the counties, without any inner water."""
    rings: list[tuple[int, int, np.ndarray]] = []                      # region, polygon, points in steps
    count = 0
    for region, shape in parts.items():
        for p in polygons(shape):
            for ring in (p.exterior, *p.interiors):
                xy = in_reach(np.rint((shapely.get_coordinates(ring) - corner) * STEPS).astype(int)[:-1])
                rings.append((REGIONS.index(region) + 1, count, xy))
            count += 1
    size = SQUARE * STEPS
    used: dict[tuple, int] = {}
    edges = [np.stack([xy, np.roll(xy, -1, axis=0)], axis=1) for _, _, xy in rings]
    for pairs in edges:
        for a, b in pairs.tolist():
            key = (*a, *b) if a < b else (*b, *a)
            used[key] = used.get(key, 0) + 1
    out: list[int] = [count]
    last, shores = -1, 0
    for (region, polygon, xy), pairs in zip(rings, edges):
        if polygon != last:
            out += [region, sum(1 for _, p, _ in rings if p == polygon)]
            last = polygon
        middle = shapely.points(pairs.mean(axis=1) / STEPS + corner)
        is_border, at_sea = (shapely.dwithin(middle, line, reach) if not line.is_empty else np.zeros(len(xy), bool) for line, reach in ((border, NEAR), (outline, SEA)))
        out.append(len(xy))
        for (x, y), (a, b), abroad, sea in zip(in_steps(xy).tolist(), pairs.tolist(), is_border.tolist(), at_sea.tolist()):
            on_side = any(a[i] == b[i] and a[i] in (0, size) for i in (0, 1))
            is_shore = not on_side and not abroad and used[(*a, *b) if a < b else (*b, *a)] == 1
            shores += is_shore
            out += [x << 1 | is_shore, y << 1 | (is_shore and not sea)]
    return np.array(out, dtype="<u2") if shores else None


class Shores:
    """Works out the land of one square after the other."""

    def __init__(self, ctx: Context) -> None:
        states = read_shapes("base/us_states.geojson")
        self.regions = {region: shapely.union_all([shape for p, shape in states if region_of(p["postal"]) == region]) for region in REGIONS}
        self.home = shapely.union_all(list(self.regions.values()))
        # Both sets of shapes share their points along a land border. What they share is no shore.
        self.abroad = shapely.union_all([s for _, s in read_shapes("base/neighbors.geojson", abroad=True)])
        self.border = shapely.intersection(shapely.boundary(self.home), shapely.boundary(self.abroad))
        shore = shapely.difference(shapely.boundary(self.home), shapely.buffer(self.border, 0.01))
        boxes = {(c, r): shapely.box(*square(c, r)) for r in range(26) for c in range(39)}
        self.coastal = [place for place, box in boxes.items() if shapely.intersects(box, shore)]
        counties = [(row["GEOID"], to_plane(shape)) for row, shape in read_zip(inputs(ctx)[0].path, lambda r: r["STUSPS"] in STATE_TO_PADD and r["STUSPS"] != "AK")]
        self.water = Harbours(ctx, counties)
        self.places = [place for place, box in boxes.items() if place in self.coastal or self.water.touches(box)]
        coast = shapely.STRtree([boxes[place] for place in self.coastal])
        lakes = [p for row, shape in read_shapes("base/lakes.geojson") if row["kind"] != "great_lake" for p in polygons(shape) if p.area >= POND]
        self.lakes = shapely.STRtree(lakes)
        self.fine = shapely.coverage_simplify(np.array([shape for _, shape in counties if len(coast.query(shape))], dtype=object), TOLERANCE)
        self.tree = shapely.STRtree(self.fine)

    def land(self, col: int, row: int) -> tuple[dict[str, BaseGeometry], BaseGeometry]:
        """The land of one square by region, and the outline of its counties."""
        box = shapely.box(*square(col, row))
        around = box.buffer(MARGIN, join_style="mitre")
        if (col, row) in self.coastal:
            found = self.fine[self.tree.query(around, predicate="intersects")]
            if not len(found):
                return {}, shapely.Polygon()
            whole = shapely.clip_by_rect(shapely.coverage_union_all(found), *around.bounds)
            outline = shapely.boundary(whole)
        else:                                      # Without a coast the usual outline is right. Only the water is cut out of it.
            whole, outline = shapely.intersection(self.home, around), shapely.Polygon()
        water = self.water.around(around)
        for narrow, smallest in RULES:
            fine = calm(water, narrow)
            # Lakes far from any dock have no fine shape. They come from the shapes of the whole country, or they would disappear here.
            others = [lake for lake in self.lakes.geometries[self.lakes.query(box, predicate="intersects")] if shapely.intersection(lake, fine).area < 0.3 * lake.area]
            land = shapely.difference(whole, shapely.union_all([fine, *others]))
            land = clean(shapely.clip_by_rect(land, *square(col, row)), smallest)
            if water.is_empty or shapely.get_num_coordinates(land) <= MOST_POINTS:
                break
        here = self.border_near(col, row)
        if not here.is_empty:
            # Along a land border the fine shape must reach the coarse neighbour, or a strip of sea would open between them.
            land = shapely.union(land, shapely.intersection(shapely.intersection(self.home, shapely.buffer(here, NEAR)), box))
        return by_region(land, {r: shapely.intersection(s, box.buffer(5)) for r, s in self.regions.items()}), outline

    def border_near(self, col: int, row: int) -> BaseGeometry:
        return shapely.intersection(self.border, shapely.box(*square(col, row)).buffer(NEAR))


def build(ctx: Context) -> list[dict]:
    shores = Shores(ctx)
    parts: list[tuple[int, int, np.ndarray]] = []
    lands: dict[tuple[int, int], BaseGeometry] = {}
    for col, row in shores.places:
        land, outline = shores.land(col, row)
        data = packed(land, square(col, row)[:2], shores.border_near(col, row), outline) if land else None
        if data is not None:
            parts.append((col, row, data))
            lands[col, row] = shapely.union_all(list(land.values()))
    rivers = Rivers(lands, shores.abroad)
    parts = [(col, row, np.concatenate([data, rivers.packed(col, row)])) for col, row, data in parts]

    index, start = [], 0
    for col, row, data in parts:
        index += [col, row, start, len(data)]
        start += len(data)
    content = np.array([MARK, VERSION, SQUARE, STEPS, len(parts), *index], dtype="<u4").tobytes() + np.concatenate([d for *_, d in parts]).tobytes()
    if len(content) > MOST_BYTES:
        raise ValueError(f"shores: {len(content):,} bytes is over the limit of {MOST_BYTES:,}")
    atomic_write_bytes(GEO_DIR / NAME, content)
    return [manifest_entry(
        id="shores", title="Fine shores of the lower 48 states and Hawaii", path=NAME, format="binary", geometry_type="Polygon", feature_count=len(parts),
        size=len(content), credits=[CENSUS, WATER, *credit(ctx, *WORLD)], files=[*inputs(ctx), *shores.water.files.values(), *(file(ctx, name) for name in WORLD)],
        notes=f"The land around every coast and every petroleum dock, for close views, in {len(parts)} squares of {SQUARE} km on the map plane (EPSG:5070). Bends smaller than about {TOLERANCE * 1000:.0f} metres, "
              f"waters narrower than {RULES[0][0] * 1000:.0f} metres, islands under {RULES[0][1]} square km and ponds under {POND} square km are left out, and more than that in broken marshes. Rivers and inner harbours are cut out in {len(shores.water.files)} counties: those within {HARBOUR} km of a petroleum dock, and those that share a wide water with them. "
              f"Elsewhere the land runs across rivers, and lakes keep the lighter shapes of the lakes layer. Lines of the rivers layer follow, except where they run beside such water within {BESIDE} km. Regions are cut along the borders of us_states. Alaska keeps the lighter shapes of us_states. tools/geo_shores.py describes the format.",
        fields={"region": "1 to 7: " + ", ".join(REGIONS), "shore": "Whether an edge is a shore, and not a border or the side of a square", "bank": "Whether that shore is the bank of an inner water", "rank": "Rank of a river, 1 for the Mississippi to 9"},
        checks={"counties_with_water": len(shores.water.files), "points": sum(len(d) for *_, d in parts) // 2, "rivers": len(rivers.ranks)},
        # The entry holds a hash for each file, and `files` is also the name of an argument for the downloads.
    ) | {"files": {NAME: hashlib.sha256(content).hexdigest()}}]
