"""Terrain shading for the map, as small transparent tiles in Web Mercator.

A tile is black where the ground turns away from the light and white where it faces it. Level
ground is fully transparent, so the map style keeps control of the land and water colours. The
sea floor is shaded too, but faintly, and shallow sea is a little lighter than deep sea: the
edge of the Gulf shelf is a useful landmark. Lakes are left blank.

Heights come from the open Terrain Tiles on AWS, one height tile for each tile made here. Shade
at a tile's edge uses heights from the tile next to it, so no seams show.
"""

from __future__ import annotations

import io
import json
import math
from concurrent.futures import ThreadPoolExecutor
from typing import Iterator

import numpy as np
from geo_common import GEO_DIR, Context, Credit, RawFile, atomic_write_bytes, manifest_entry
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter

TILE_URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
FOLDER = GEO_DIR / "terrain"
WEST, SOUTH, EAST, NORTH = -170.0, 15.0, -50.0, 72.0
FIRST_ZOOM, LAST_ZOOM = 2, 7
SIZE = 256
DOWNLOADS_AT_ONCE = 4
MAX_BYTES = 45_000_000

MARGIN = 8                                   # pixels borrowed from neighbouring tiles
SMOOTHING, SEA_SMOOTHING = 0.7, 1.6          # pixels; calms noise in the heights, more so at sea, where the source is coarser
# How much to stretch heights before shading. Slopes look gentler from further out, so low zooms
# need more. These values give land in the lower 48 states the same contrast at every zoom.
STRETCH = {2: 29.5, 3: 19.0, 4: 11.6, 5: 7.3, 6: 4.7, 7: 2.95}
LIGHTS = ((315, 45, 0.6), (350, 50, 0.2), (270, 50, 0.2))      # direction, height above the horizon, share
DARKEST, BRIGHTEST = 0.9, 0.4                # strongest black and white, as opacity
SEA_STRENGTH = 0.4                           # shade on the sea floor, against 1 on land
SHELF_LIGHT, SHELF_TOP, SHELF_FOOT = 0.03, -150.0, -700.0      # extra light on shallow sea, and the depths in metres where it starts to fade and ends
HIGHEST = 6200.0                             # Denali is 6,190 m; a few source tiles hold single false peaks above this


def check_png(data: bytes) -> None:
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG image")


def world_pixels(lon, lat, z: int) -> tuple[np.ndarray, np.ndarray]:
    """Position in pixels from the top left corner of the world at this zoom."""
    n = SIZE * 2**z
    return (np.asarray(lon) + 180) / 360 * n, (1 - np.arcsinh(np.tan(np.radians(lat))) / np.pi) / 2 * n


def tile_range(z: int) -> tuple[range, range]:
    """Columns and rows of tiles that cover the area at this zoom."""
    (left, right), (top, bottom) = world_pixels([WEST, EAST], [NORTH, SOUTH], z)
    return range(int(left // SIZE), math.ceil(right / SIZE)), range(int(top // SIZE), math.ceil(bottom / SIZE))


def download(ctx: Context, z: int) -> dict[tuple[int, int], RawFile]:
    """Height tiles for one zoom. Each column has its own folder, which keeps the download records small."""
    columns, rows = tile_range(z)
    wanted = [(x, y) for x in columns for y in rows]
    with ThreadPoolExecutor(DOWNLOADS_AT_ONCE) as pool:
        files = pool.map(lambda t: ctx.fetch(f"aws_terrain/{z}/{t[0]}", f"{t[1]}.png", TILE_URL.format(z=z, x=t[0], y=t[1]), check_png), wanted)
        return dict(zip(wanted, files))


# ---------------------------------------------------------------------------
# Shading
# ---------------------------------------------------------------------------
def _heights(file: RawFile) -> np.ndarray:
    rgb = np.asarray(Image.open(file.path).convert("RGB"), dtype=np.float32)
    return np.minimum(rgb[..., 0] * 256 + rgb[..., 1] + rgb[..., 2] / 256 - 32768, HIGHEST)


def strips(files: dict[tuple[int, int], RawFile], z: int) -> Iterator[tuple[int, np.ndarray]]:
    """Heights for one row of tiles at a time, with a margin from the rows above and below."""
    columns, rows = tile_range(z)
    held: dict[int, np.ndarray] = {}
    for y in rows:
        for wanted in (y - 1, y, y + 1):
            if wanted in rows and wanted not in held:
                held[wanted] = np.hstack([_heights(files[x, wanted]) for x in columns])
        held.pop(y - 2, None)
        above = held[y - 1][-MARGIN:] if y - 1 in rows else np.repeat(held[y][:1], MARGIN, axis=0)
        below = held[y + 1][:MARGIN] if y + 1 in rows else np.repeat(held[y][-1:], MARGIN, axis=0)
        yield y, np.pad(np.vstack([above, held[y], below]), ((0, 0), (MARGIN, MARGIN)), mode="edge")


def shade(height: np.ndarray, y: int, z: int) -> np.ndarray:
    """Shade for one row of tiles: below 0 is black opacity, above 0 is white opacity."""
    line = y * SIZE - MARGIN + np.arange(height.shape[0]) + 0.5
    lat = np.arctan(np.sinh(np.pi * (1 - 2 * line / (SIZE * 2**z))))
    metres = (156543.034 * np.cos(lat) / 2**z)[:, None]                    # ground size of a pixel
    sea = np.clip(-height / 20, 0, 1)
    down, east = np.gradient(gaussian_filter(height, SMOOTHING) * (1 - sea) + gaussian_filter(height, SEA_SMOOTHING) * sea)
    east, north = east / metres * STRETCH[z], -down / metres * STRETCH[z]
    length = np.sqrt(1 + east**2 + north**2)
    change = np.zeros_like(height)
    for azimuth, elevation, share in LIGHTS:
        a, e = math.radians(azimuth), math.radians(elevation)
        change += share * ((math.sin(e) - math.cos(e) * (east * math.sin(a) + north * math.cos(a))) / length - math.sin(e))
    out = np.where(change < 0, np.maximum(change / 0.75, -1) * DARKEST, np.minimum(change / 0.30, 1) * BRIGHTEST) * (1 - (1 - SEA_STRENGTH) * sea)
    shelf = np.clip((height - SHELF_FOOT) / (SHELF_TOP - SHELF_FOOT), 0, 1)
    out += shelf * shelf * (3 - 2 * shelf) * sea * SHELF_LIGHT
    return out[MARGIN:-MARGIN, MARGIN:-MARGIN]


def lake_mask(lakes: list[list[np.ndarray]], z: int, y: int, left: int, width: int) -> np.ndarray:
    """True on lakes, for one row of tiles."""
    image = Image.new("1", (width, SIZE))
    draw = ImageDraw.Draw(image)
    top = y * SIZE
    for rings in lakes:
        for number, ring in enumerate(rings):
            px, py = world_pixels(ring[:, 0], ring[:, 1], z)
            if py.max() >= top and py.min() < top + SIZE and px.max() - px.min() > 1:
                draw.polygon(list(zip((px - left).tolist(), (py - top).tolist())), fill=int(number == 0))
    return np.asarray(image)


def lake_rings() -> list[list[np.ndarray]]:
    """Outlines of the mapped lakes. The heights hold the beds of the Great Lakes in patches, which look like mistakes."""
    features = json.loads((GEO_DIR / "base" / "lakes.geojson").read_bytes())["features"]
    polygons = [p for f in features for p in (f["geometry"]["coordinates"] if f["geometry"]["type"] == "MultiPolygon" else [f["geometry"]["coordinates"]])]
    return [[np.array(ring) for ring in p] for p in polygons]


def _nearest_step(*spans: tuple[int, int, int]) -> np.ndarray:
    steps = np.array(sorted({v for span in spans for v in range(*span)}))
    return steps[np.abs(np.arange(256)[:, None] - steps).argmin(axis=1)].astype(np.uint8)


# Opacity steps, out of 255. Fewer steps make smaller files. On near-black land the eye sees small
# changes in white, but not in black: eight steps of black change the colour by less than one level.
WHITE_STEPS = _nearest_step((0, 8, 1), (8, 40, 2), (40, 256, 4))
BLACK_STEPS = _nearest_step((0, 48, 4), (48, 256, 8))


def tile_bytes(part: np.ndarray) -> bytes:
    alpha = np.clip(np.rint(np.abs(part) * 255), 0, 255).astype(np.uint8)
    alpha = np.where(part > 0, WHITE_STEPS[alpha], BLACK_STEPS[alpha])
    white = np.where((part > 0) & (alpha > 0), 255, 0).astype(np.uint8)
    out = io.BytesIO()
    Image.fromarray(np.dstack([white, white, white, alpha])).save(out, "WEBP", lossless=True, quality=60, method=4)
    return out.getvalue()


# ---------------------------------------------------------------------------
# Building the set
# ---------------------------------------------------------------------------
# Each height tile names its own sources in a header (x-amz-meta-x-imagery-sources). On 29 December 2026
# all 1,994 tiles used here named only SRTM, GMTED2010 and ETOPO1, which are in the public domain.
ATTRIBUTION = ("Terrain: SRTM and GMTED2010 data courtesy of the U.S. Geological Survey, ETOPO1 data from the U.S. National Oceanic and Atmospheric Administration, "
               "tiles by Mapzen")
# The makers' full wording covers sources from all over the world, most of them not used here:
# https://github.com/tilezen/joerd/blob/master/docs/attribution.md
FULL_ATTRIBUTION = (
    "ArcticDEM terrain data DEM(s) were created from DigitalGlobe, Inc., imagery and funded under National Science Foundation awards 1043681, 1559691, and 1542736; "
    "Australia terrain data © Commonwealth of Australia (Geoscience Australia) 2017; Austria terrain data © offene Daten Österreichs – Digitales Geländemodell (DGM) Österreich; "
    "Canada terrain data contains information licensed under the Open Government Licence – Canada; "
    "Europe terrain data produced using Copernicus data and information funded by the European Union - EU-DEM layers; "
    "Global ETOPO1 terrain data U.S. National Oceanic and Atmospheric Administration; Mexico terrain data source: INEGI, Continental relief, 2016; "
    "New Zealand terrain data Copyright 2011 Crown copyright (c) Land Information New Zealand and the New Zealand Government (All rights reserved); "
    "Norway terrain data © Kartverket; United Kingdom terrain data © Environment Agency copyright and/or database right 2015. All rights reserved; "
    "United States 3DEP (formerly NED) and global GMTED2010 and SRTM terrain data courtesy of the U.S. Geological Survey.")
CREDIT = Credit(
    "Terrain Tiles on AWS Open Data, made by Mapzen from USGS, NASA and NOAA height data", "https://registry.opendata.aws/terrain-tiles/",
    "Public domain. The height tiles used here come only from SRTM, GMTED2010 and ETOPO1, all in the public domain in the United States. The makers of the tiles ask users to show the "
    "attribution text.", "Height tiles made in 2017 from surveys of 2000 to 2010", ATTRIBUTION)


def make_zoom(files: dict[tuple[int, int], RawFile], z: int, lakes: list[list[np.ndarray]]) -> dict[str, int]:
    """Write every tile of one zoom. Returns the size of each file."""
    columns, _ = tile_range(z)
    sizes: dict[str, int] = {}

    def save(x: int, y: int, part: np.ndarray) -> None:
        data = tile_bytes(part)
        atomic_write_bytes(FOLDER / str(z) / str(x) / f"{y}.webp", data)
        sizes[f"{z}/{x}/{y}"] = len(data)

    with ThreadPoolExecutor(4) as pool:
        for y, height in strips(files, z):
            shaded = shade(height, y, z)
            shaded[lake_mask(lakes, z, y, columns[0] * SIZE, shaded.shape[1])] = 0
            list(pool.map(lambda i: save(columns[i], y, shaded[:, i * SIZE:(i + 1) * SIZE]), range(len(columns))))
    return sizes


def build(ctx: Context) -> list[dict]:
    lakes, sizes, used = lake_rings(), {}, []
    for z in range(FIRST_ZOOM, LAST_ZOOM + 1):
        files = download(ctx, z)
        used += files.values()
        sizes |= make_zoom(files, z, lakes)
    for old in FOLDER.rglob("*.webp"):
        if old.relative_to(FOLDER).with_suffix("").as_posix() not in sizes:
            old.unlink()
    total = sum(sizes.values())
    if total > MAX_BYTES:
        raise ValueError(f"terrain: {total:,} bytes is over the limit of {MAX_BYTES:,}")
    by_zoom = {str(z): sum(k.startswith(f"{z}/") for k in sizes) for z in range(FIRST_ZOOM, LAST_ZOOM + 1)}
    return [manifest_entry(
        id="terrain", title="Terrain shading", path="terrain/{z}/{x}/{y}.webp", format="raster_tiles", geometry_type="Raster", feature_count=len(sizes), size=total,
        credits=[CREDIT], files=used, fields={},
        notes="Shaded relief for land and, more faintly, the sea floor. Black pixels are shade and white pixels are light; the opacity of the pixel carries the strength, so land and water colours "
              "show through. Shallow sea is slightly lighter than deep sea, which marks the edge of the continental shelf. Heights are stretched to show relief, more at low zooms: read the shading as "
              "a picture, not as a measurement. Lakes are blank. Every tile inside the bounds exists.",
        checks={"tiles_by_zoom": by_zoom, "largest_tile_bytes": max(sizes.values())}, tile_size=SIZE, min_zoom=FIRST_ZOOM, max_zoom=LAST_ZOOM, scheme="xyz", bounds=[WEST, SOUTH, EAST, NORTH],
        attribution_full=FULL_ATTRIBUTION)]
