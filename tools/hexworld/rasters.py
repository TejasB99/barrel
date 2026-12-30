"""Every source on one grid: pixels of 1 km on the map plane, insets included.

The hexagon statistics and the shaded relief both read these rasters. They live in ``data/work/hexworld`` as plain
NumPy files and are read through memory maps, so the whole build stays under 400 MB. Row 0 is the southernmost row.
"""

from __future__ import annotations

import json
import sys
from functools import lru_cache
from typing import Callable, Iterator

import geo
import numpy as np
import shapely
from geo import EXTENT, INSETS, LOWER_48
from PIL import Image
from pyproj import Proj
from sources import BARE_NONE, BASE, ROOT, WORK, Context, bare_ground, land_cover
from shapely.geometry import MultiPolygon
from shapely.geometry.base import BaseGeometry

from barrel.store.raw import replace_when_free  # noqa: E402

# Hexagons on the edge of the grid reach past the drawn extent, so the rasters do too.
X0, Y0 = EXTENT.x0 - 30, EXTENT.y0 - 30
COLS, ROWS = int(EXTENT.x1 - EXTENT.x0) + 90, int(EXTENT.y1 - EXTENT.y0) + 70
STRIP = 128
FOREIGN = 255
NAMES = {"height": np.int16, "owner": np.uint8, "lake": np.uint8, "cover": np.uint8, "bare": np.uint8}

# Surface of the Great Lakes in metres above sea level (NOAA long-term means). The height tiles hold parts of the lake beds instead.
GREAT_LAKES = {"Lake Superior": 183, "Lake Huron": 176, "Lake Michigan": 176, "Lake St. Clair": 175, "Lake Erie": 174, "Lake Ontario": 75}
SHORE_GAP = 6            # km. Census and Natural Earth draw the Great Lakes' shores differently; land outside both is lake.


def load(name: str) -> np.ndarray:
    return np.load(WORK / f"{name}.npy", mmap_mode="r")


def make(names: tuple[str, ...], paint_all: Callable[..., None]) -> None:
    """Paint new rasters, and put them in the place of the old ones only when they are complete: other scripts read them too."""
    WORK.mkdir(parents=True, exist_ok=True)
    parts = [WORK / f"{name}.part.npy" for name in names]
    arrays = [np.lib.format.open_memmap(part, mode="w+", dtype=NAMES[name], shape=(ROWS, COLS)) for name, part in zip(names, parts)]
    paint_all(*arrays)
    for array in arrays:
        array.flush()
    del array, arrays                                           # Windows does not rename a file that is still open
    for name, part in zip(names, parts):
        replace_when_free(part, WORK / f"{name}.npy")


def axes() -> tuple[np.ndarray, np.ndarray]:
    """Middle of every column and of every row, in km."""
    return X0 + np.arange(COLS) + 0.5, Y0 + np.arange(ROWS) + 0.5


def strips(size: int = STRIP) -> Iterator[slice]:
    return (slice(r, min(r + size, ROWS)) for r in range(0, ROWS, size))


def window(rect: tuple[float, float, float, float]) -> tuple[slice, slice]:
    x0, y0, x1, y1 = rect
    return slice(round(y0 - Y0), round(y1 - Y0)), slice(round(x0 - X0), round(x1 - X0))


# ---------------------------------------------------------------------------
# Shapes
# ---------------------------------------------------------------------------
def shapes(path: str) -> list[tuple[dict, BaseGeometry]]:
    features = json.loads((BASE / path).read_bytes())["features"]
    return [(f["properties"], shapely.from_geojson(json.dumps(f["geometry"]))) for f in features]


def fill(target: np.ndarray, shape: BaseGeometry, value: int, where: np.ndarray | None = None) -> None:
    """Paint a polygon, given in pixels, onto the pixels whose middle lies inside it.

    Every edge flips the pixels to its right, row by row, so an odd number of flips means inside. Holes and islands need
    no special care, and unlike a drawing library nothing is widened by its outline.
    """
    height, width = target.shape
    starts, ends = [], []
    for part in shapely.get_parts(shape):
        for ring in (part.exterior, *part.interiors):
            xy = shapely.get_coordinates(ring)
            starts.append(xy[:-1])
            ends.append(xy[1:])
    if not starts:
        return
    a, b = np.concatenate(starts), np.concatenate(ends)
    low, high = np.minimum(a[:, 1], b[:, 1]), np.maximum(a[:, 1], b[:, 1])
    first, last = np.clip(np.ceil(low - 0.5), 0, height).astype(int), np.clip(np.ceil(high - 0.5), 0, height).astype(int)
    count = last - first
    if not count.sum():
        return
    edge = np.repeat(np.arange(len(count)), count)
    row = first[edge] + np.arange(len(edge)) - np.repeat(np.cumsum(count) - count, count)
    x = a[edge, 0] + (row + 0.5 - a[edge, 1]) * (b[edge, 0] - a[edge, 0]) / (b[edge, 1] - a[edge, 1])
    col = np.clip(np.ceil(x - 0.5), 0, width).astype(int)
    top, bottom, left, right = row.min(), row.max() + 1, col.min(), min(col.max() + 1, width)
    flips = np.zeros((bottom - top, right - left + 1), np.uint8)
    np.add.at(flips, (row - top, np.minimum(col, right) - left), 1)
    inside = (np.cumsum(flips, axis=1, dtype=np.uint32)[:, :-1] & 1).astype(bool)
    part = target[top:bottom, left:right]
    if where is not None:
        inside &= where[top:bottom, left:right]
    part[inside] = value


def on_plane(shape: BaseGeometry, projection, box: tuple[float, float, float, float], place) -> BaseGeometry:
    """Project a shape, keep the part inside a box, and express it in pixels."""
    shape = shapely.clip_by_rect(shape, -180, 5, 180, 84)       # the far south has no place on this projection
    flat = shapely.transform(shape, lambda c: np.column_stack(projection(c[:, 0], c[:, 1])))
    flat = flat if flat.is_valid else shapely.make_valid(flat)
    parts = [p for p in shapely.get_parts(shapely.clip_by_rect(flat, *box)) if p.geom_type == "Polygon"]
    return shapely.transform(MultiPolygon(parts), place)


def state_codes() -> list[str]:
    """Postal codes in file order. The number of a state is its place in this list, from 1; 0 means none."""
    return [p["postal"] for p, _ in shapes("base/us_states.geojson")]


@lru_cache
def lake_names() -> list[str]:
    return [p.get("name") or "" for p, _ in shapes("base/lakes.geojson")]


def paint(owner: np.ndarray, lake: np.ndarray) -> None:
    states, lakes = shapes("base/us_states.geojson"), shapes("base/lakes.geojson")
    foreign = shapes("base/neighbors.geojson") + [s for s in shapes("base/world_land.geojson") if not s[0]["detailed"]]
    great = [(p, s) for p, s in lakes if p["kind"] == "great_lake"]
    views = [(LOWER_48, (X0, Y0, X0 + COLS, Y0 + ROWS), lambda c: c - (X0, Y0), (slice(None), slice(None)), lambda code: code not in ("AK", "HI"))]
    for inset in INSETS:
        (mx, my), (sx, sy), scale, (x0, y0, x1, y1) = inset.middle, inset.source, inset.scale, inset.rect
        reach = (sx + (x0 - mx) / scale, sy + (y0 - my) / scale, sx + (x1 - mx) / scale, sy + (y1 - my) / scale)
        views.append((inset.projection, reach, lambda c, i=(mx - x0, my - y0, sx, sy, scale): np.column_stack([i[0] + (c[:, 0] - i[2]) * i[4], i[1] + (c[:, 1] - i[3]) * i[4]]),
                      window(inset.rect), lambda code, only=inset.id: code == only))
    for projection, box, place, part, wanted in views:
        land, water = owner[part], lake[part]
        land[:] = water[:] = 0

        def draw(target, shape, value, where=None):
            fill(target, on_plane(shape, projection, box, place), value, where)

        for _, shape in foreign:
            draw(land, shape, FOREIGN)
        # Large states first, so that a small one inside a hole of a larger one stays.
        for i, (p, shape) in sorted(enumerate(states, 1), key=lambda s: -s[1][1].area):
            if wanted(p["postal"]):
                draw(land, shape, i)
        for i, (p, shape) in enumerate(lakes, 1):
            draw(water, shape, i)
        if projection is LOWER_48:
            for p, shape in great:
                flat = shapely.transform(shape, lambda c: np.column_stack(projection(c[:, 0], c[:, 1])))
                fill(water, shapely.transform(flat.buffer(SHORE_GAP), place), lake_names().index(p["name"]) + 1, (land == 0) & (water == 0))


# ---------------------------------------------------------------------------
# Heights
# ---------------------------------------------------------------------------
TILES = ROOT / "data" / "raw" / "aws_terrain"
TILE = 256
HIGHEST = 6200           # Denali is 6,190 m; a few source tiles hold single false peaks above this


@lru_cache(maxsize=420)
def _tile(z: int, x: int, y: int) -> np.ndarray | None:
    path = TILES / str(z) / str(x) / f"{y}.png"
    if not path.exists():
        return None
    with Image.open(path) as image:
        rgb = np.asarray(image.convert("RGB"), dtype=np.int32)
    return np.minimum(rgb[..., 0] * 256 + rgb[..., 1] - 32768, HIGHEST).astype(np.int16)


def height_at(lon: np.ndarray, lat: np.ndarray, z: int) -> np.ndarray:
    """Height in metres at each point, straight-line between the four nearest pixels. Uses coarser tiles where fine ones are missing."""
    n = TILE * 2**z
    px = (lon + 180) / 360 * n - 0.5
    py = (1 - np.arcsinh(np.tan(np.radians(lat))) / np.pi) / 2 * n - 0.5
    left, top = np.floor(px).astype(np.int64), np.floor(py).astype(np.int64)
    fx, fy = (px - left).astype(np.float32), (py - top).astype(np.float32)
    total, missing = np.zeros(lon.shape, np.float32), np.zeros(lon.shape, bool)
    for dx, dy, weight in ((0, 0, (1 - fx) * (1 - fy)), (1, 0, fx * (1 - fy)), (0, 1, (1 - fx) * fy), (1, 1, fx * fy)):
        col, row = (left + dx) % n, np.clip(top + dy, 0, n - 1)
        key = (row // TILE) * 2**z + col // TILE
        value = np.zeros(lon.shape, np.float32)
        for k in np.unique(key):
            here, tile = key == k, _tile(z, int(k % 2**z), int(k // 2**z))
            if tile is None:
                missing |= here
            else:
                value[here] = tile[row[here] % TILE, col[here] % TILE]
        total += value * weight
    if missing.any():
        total[missing] = height_at(lon[missing], lat[missing], z - 1) if z > 2 else -4000
    return total


ZOOM = {"US": 7, "AK": 5, "HI": 7}           # one tile pixel is about 0.9, 2.3 and 1.1 km of real ground


def build_heights(out: np.ndarray) -> None:
    xs, ys = axes()
    for rows in strips(64):
        x, y = np.meshgrid(xs, ys[rows])
        strip = np.empty(x.shape, np.float32)
        lon, lat = LOWER_48(x, y, inverse=True)
        # Blocks of columns keep the list of tiles for each step short.
        for cols in (slice(c, c + 320) for c in range(0, COLS, 320)):
            strip[:, cols] = height_at(lon[:, cols], lat[:, cols], ZOOM["US"])
        for inset in INSETS:
            here = geo.in_rect(inset.rect, x, y)
            if here.any():
                strip[here] = height_at(*inset.inverse(x[here], y[here]), ZOOM[inset.id])
        out[rows] = np.rint(strip)


# ---------------------------------------------------------------------------
# Land cover
# ---------------------------------------------------------------------------
def build_cover(ctx: Context, out: np.ndarray) -> None:
    covers = land_cover(ctx)
    xs, ys = axes()
    _, main = covers["US"]
    for rows in strips():
        x, y = np.meshgrid(xs, ys[rows])
        strip = main.at(x, y)
        for inset in INSETS:
            here = geo.in_rect(inset.rect, x, y)
            if here.any():
                about, grid = covers[inset.id]
                own = geo.albers(about.lat0, *((-154, 55, 65) if inset.id == "AK" else (-157, 8, 18)))
                strip[here] = grid.at(*own(*inset.inverse(x[here], y[here])))
        out[rows] = strip


def build_bare(ctx: Context, out: np.ndarray) -> None:
    """Bare ground in percent. Covers the West only; everywhere else holds ``BARE_NONE``."""
    grid, mercator = bare_ground(ctx), Proj("EPSG:3857")
    xs, ys = axes()
    for rows in strips():
        x, y = np.meshgrid(xs, ys[rows])
        mx, my = mercator(*LOWER_48(x, y, inverse=True))
        strip = grid.at(mx / 1000, my / 1000, BARE_NONE)
        for inset in INSETS:
            strip[geo.in_rect(inset.rect, x, y)] = BARE_NONE
        out[rows] = strip


def build(ctx: Context, only: set[str] | None = None) -> None:
    steps = {("owner", "lake"): paint, ("cover",): lambda out: build_cover(ctx, out), ("bare",): lambda out: build_bare(ctx, out), ("height",): build_heights}
    for names, paint_all in steps.items():
        if not only or only & set(names):
            make(names, paint_all)


if __name__ == "__main__":
    import time

    from sources import context

    for name in sys.argv[1:] or [None]:
        began = time.perf_counter()
        build(context(), {name} if name else None)
        print(name or "all", f"{time.perf_counter() - began:.1f} s")
