"""Build the terrain of Hex World in ``data/geo/hex``, with the platforms and oil fields in ``data/geo/infra``.

    ./.venv/Scripts/python.exe -X utf8 tools/hexworld/build.py                everything, from the measurements on disk
    ./.venv/Scripts/python.exe -X utf8 tools/hexworld/build.py --only levels  only the hexagons, after a change of the rules
    ./.venv/Scripts/python.exe -X utf8 tools/hexworld/build.py --fresh        measure again from the downloads
    ./.venv/Scripts/python.exe -X utf8 tools/hexworld/build.py --refresh      ask the sources for newer copies first

The steps are: rasters (1 km), measurements for each hexagon, rules, files. ``docs/HEX_WORLD_SPEC.md`` section 3 describes
the files and ``frontend/src/map/engine/world.ts`` reads them. Run ``check.py`` afterwards.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict

import geo
import heights
import hexes
import infra
import numpy as np
import rasters as R
import relief
import rules
import shapely
from geo import CHUNK, INSETS, LARGE, LOWER_48, SMALL, HexGrid
from rules import COVER, RELIEF, C
from sources import BASE, ROOT, WORK, context, credits

from barrel.core.taxonomy import STATE_TO_PADD, STATE_TO_SUBPADD  # noqa: E402
from build_geo import write_manifest  # noqa: E402
from geo_common import atomic_write_bytes, utc_now  # noqa: E402
from geo_water import middle_dock  # noqa: E402

OUT = BASE / "hex"
MANIFEST = OUT / "manifest.json"
REACH = 40                      # km that the small hexagons go past the edge of the country
CITY = 50_000                   # people. On the coast, a city of this size keeps its ground as a petroleum port does
DOCKS = 3                       # docks for petroleum that make a hexagon part of a port
REGIONS = ("P1A", "P1B", "P1C", "P2", "P3", "P4", "P5")
FIELDS = (("cell", "u32"), ("elev", "i16"), ("rough", "i16"), ("cover", "u8"), ("relief", "u8"), ("region", "u8"), ("state", "u8"), ("forest", "u8"), ("urban", "u8"), ("coast", "u8"))
TYPES = {"u32": "<u4", "i16": "<i2", "u8": "u1"}


def refineries() -> tuple[np.ndarray, list[str]]:
    """Longitude and latitude of every refinery, and its state."""
    with open(ROOT / "data" / "reference" / "refinery_locations.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    return np.array([(float(r["lon"]), float(r["lat"])) for r in rows]), [r["state"] for r in rows]


def ports_and_cities(grid: HexGrid) -> tuple[np.ndarray, np.ndarray]:
    """Longitude and latitude of every petroleum port and larger city, and whether it is one of ours. Cities of Canada and Mexico count too.

    A petroleum port has docks that handle petroleum in the list of the Corps of Engineers. It stands at the middle one of
    them, and also in each hexagon with several, because the docks of one port can line a river for a hundred kilometres.
    If every single dock counted, two of them would close Puget Sound. A dock that belongs to no port stands for itself.
    """
    read = lambda name: json.loads((BASE / name).read_bytes())["features"]
    place = lambda features: [f["geometry"]["coordinates"] for f in features]
    docks, by_port = read("water/petroleum_docks.geojson"), defaultdict(list)
    for f in docks:
        by_port[f["properties"].get("port", f["id"]), f["properties"]["state"]].append(f["geometry"]["coordinates"])
    cell = grid.cell_at(*geo.project(*np.array(place(docks)).T))
    crowded = np.flatnonzero(np.bincount(cell[cell >= 0], minlength=grid.size)[cell] * (cell >= 0) >= DOCKS)
    ports = [*(middle_dock(np.array(group)) for group in by_port.values()), *place(docks[i] for i in crowded), *place(f for f in read("water/principal_ports.geojson") if f["properties"]["petroleum_docks"])]
    cities = [f for f in read("base/cities.geojson") if f["properties"]["population"] >= CITY]
    return np.array([*ports, *place(cities)]), np.array([True] * len(ports) + [f["properties"]["country"] == "USA" for f in cities])


def cells_of(grid: HexGrid, points: np.ndarray) -> np.ndarray:
    """True for every cell that holds one of the points."""
    out = np.zeros(grid.size, bool)
    cell = grid.cell_at(*geo.project(*points.T))
    out[cell[cell >= 0]] = True
    return out


def classify(name: str, grid: HexGrid) -> dict[str, np.ndarray]:
    """Every field of the file, for every cell of the grid."""
    with np.load(WORK / f"hex_{name}.npz") as z:
        data = dict(z)
    limits, codes = rules.LIMITS[name], R.state_codes()
    lon, lat = geo.unproject(*grid.centers)
    (plants, homes), (places, domestic) = refineries(), ports_and_cities(grid)
    land = rules.is_land(grid, data, cells_of(grid, plants), cells_of(grid, places), limits)
    ours = rules.is_ours(data, land, cells_of(grid, plants) | cells_of(grid, places[domestic]))
    cover, forest, urban = rules.cover_of(data, lon, lat, limits)
    relief = rules.relief_of(data, lon, lat, limits)

    lake = rules.is_lake(grid, data, land)
    near = np.append(land, False)[grid.neighbors].any(axis=1)
    shelf = near | (data["depth"] >= rules.SHELF_DEPTH)
    cover = np.select([ours, land, lake, shelf], [cover, C["foreign"], C["lake"], C["shelf"]], C["ocean"]).astype(np.uint8)
    relief[~land] = 0

    # A lake inside a state belongs to that state, so region plates have no holes. The Great Lakes belong to none.
    holder = data["states"] + data["lake_states"]
    held = ours | (lake & (2 * holder.sum(axis=1) >= data["pixels"]))
    state = np.where(held, np.where(ours[:, None], data["states"], holder).argmax(axis=1), 0).astype(np.uint8)
    region_of = np.array([0] + [REGIONS.index(STATE_TO_SUBPADD.get(s) or STATE_TO_PADD[s]) + 1 for s in codes], np.uint8)
    # A refinery should stand on the plate of its own region. Most of the hexagon around Memphis is Arkansas, in another one.
    for cell, home in zip(grid.cell_at(*geo.project(*plants.T)), (codes.index(s) + 1 for s in homes)):
        if region_of[state[cell]] != region_of[home] and data["states"][cell, home] >= rules.HOME_SHARE * data["pixels"][cell]:
            state[cell] = home

    level = np.where(data["lake"] > 0, np.load(WORK / "lake_levels.npy")[data["lake_id"]], data["low"])
    elev = np.select([land, lake], [data["mean"], level], np.minimum(data["depth"], -1))
    wet = np.append(~land, False)[grid.neighbors]
    percent = lambda share: np.where(ours, np.rint(share * 100), 0).astype(np.uint8)
    return {
        "cell": np.arange(grid.size), "elev": np.rint(elev).astype(np.int16), "rough": np.where(land, np.rint(data["spread"]), 0).astype(np.int16),
        "cover": cover, "relief": relief, "region": region_of[state], "state": state, "forest": percent(forest), "urban": percent(urban),
        "coast": np.where(land, (wet << np.arange(6)).sum(axis=1), 0).astype(np.uint8),
    }


def small_cells() -> np.ndarray:
    """Small hexagons to store: the country, its lakes, everything within ``REACH`` of them, and both insets."""
    states = shapely.union_all([shapely.transform(s, lambda c: np.column_stack(LOWER_48(c[:, 0], c[:, 1]))).simplify(2) for p, s in R.shapes("base/us_states.geojson") if p["postal"] not in ("AK", "HI")])
    lakes = [shapely.transform(s, lambda c: np.column_stack(LOWER_48(c[:, 0], c[:, 1]))).simplify(2) for p, s in R.shapes("base/lakes.geojson") if p["kind"] == "great_lake"]
    zone = np.zeros((R.ROWS, R.COLS), np.uint8)
    R.fill(zone, shapely.transform(shapely.union_all([states.buffer(REACH), *lakes]), lambda c: c - (R.X0, R.Y0)), 1)
    for inset in INSETS:
        zone[R.window(inset.rect)] = 1
    keep = np.zeros(SMALL.size, bool)
    for r in range(0, R.ROWS, R.STRIP):
        row, col = np.nonzero(zone[r:r + R.STRIP])
        keep[SMALL.cell_at(R.X0 + col + 0.5, R.Y0 + r + row + 0.5)] = True
    # Fill up every large hexagon that has a small one inside, so each is either fully replaced or not at all.
    parts = geo.small_inside_large(np.arange(LARGE.size))
    inner = np.where(parts[:, :7] >= 0, keep[parts[:, :7]], False).any(axis=1)
    keep[parts[inner][parts[inner] >= 0]] = True
    return np.flatnonzero(keep)


def write_level(level: int, grid: HexGrid, fields: dict[str, np.ndarray], cells: np.ndarray) -> dict:
    """Write one binary file, hexagons sorted by chunk, and return its entry in the manifest."""
    side = CHUNK if level == 0 else 3 * CHUNK
    row, col = np.divmod(cells, grid.cols)
    chunk = (row // side) * 1000 + col // side
    order = np.lexsort((cells, chunk))
    cells, chunk = cells[order], chunk[order]
    starts = np.flatnonzero(np.r_[True, chunk[1:] != chunk[:-1]])
    counts = np.diff(np.r_[starts, len(cells)])
    data = b"".join(fields[name][cells].astype(TYPES[kind]).tobytes() for name, kind in FIELDS)
    atomic_write_bytes(OUT / f"level{level}.bin", data)
    return {"level": level, "radius": grid.radius, "cols": grid.cols, "rows": grid.rows, "count": len(cells), "file": f"level{level}.bin", "sparse": len(cells) < grid.size, "bytes": len(data),
            "chunks": [{"col": int(chunk[s] % 1000), "row": int(chunk[s] // 1000), "start": int(s), "count": int(n)} for s, n in zip(starts, counts)]}


ABOUT = {
    "fields": {
        "cell": "Number of the hexagon in its grid: row x cols + column. Row 0 is the southernmost row.",
        "elev": "Mean height of the land in metres. The surface for a lake. The mean depth, below zero, for the sea.",
        "rough": "Standard deviation of the heights of the land, in metres.",
        "cover": "Place in the list `cover`: the class with the most land after grouping.",
        "relief": "Place in the list `relief`, from the local relief at the middle of the land.",
        "region": "Place in the list `regions`. 0 for sea, the Great Lakes and foreign land.",
        "state": "Place in the list `states` (postal codes). 0 as for `region`.",
        "forest": "Forest as a share of the land, 0 to 100.",
        "urban": "Developed land (low, medium and high intensity) as a share of the land, 0 to 100.",
        "coast": "Bit k is set when neighbour k is water and this hexagon is land. Neighbours run anticlockwise from the east.",
    },
    "chunks": "`col` and `row` count blocks of 12 by 12 large hexagons from the south-west corner. Both files are sorted by block, and inside a block by cell.",
    "small": f"Small hexagons cover the country, its lakes, everything within {REACH} km of them, and both insets. A large hexagon is either covered by small ones completely or holds none inside.",
    "rules": {
        "land": f"At least {rules.LAND_SHARE:.0%} of the hexagon lies inside the official coast, less than {1 - rules.LAND_SHARE:.0%} is open water and at least {rules.DRY_SHARE:.0%} is dry. A refinery keeps its hexagon. "
                f"A petroleum port or a city of {CITY:,} people keeps it from {rules.PLACE_SHARE:.0%} dry land. Sounds, necks of land, small islands and tips narrower than a hexagon follow the real coast.",
        "urban": f"Developed land is at least {rules.LIMITS['large'].urban:.0%} of the land of a large hexagon, or {rules.LIMITS['small'].urban:.0%} of a small one.",
        "desert": f"Open land with at least {rules.DESERT_BARE}% bare ground.",
        "relief": f"Local relief is the difference between the highest and the lowest point within a square of 7 km. Hills from {rules.LIMITS['large'].hills:.0f} m, mountains from {rules.LIMITS['large'].mountains:.0f} m. Peaks are mountains above the trees.",
        "region": f"The state with the most land. The region of a refinery wins its hexagon from {rules.HOME_SHARE:.0%} of the ground, and so does the country at a refinery, petroleum port or city on the border.",
    },
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", nargs="+", choices=("levels", "relief", "infra"), default=("levels", "relief", "infra"), metavar="PART", help="levels, relief or infra")
    parser.add_argument("--fresh", action="store_true", help="measure again from the downloads")
    parser.add_argument("--refresh", action="store_true", help="ask the sources for newer copies first")
    args = parser.parse_args()
    ctx = context(args.refresh)
    if "infra" in args.only or not (infra.PLATFORMS_FILE.exists() and infra.FIELDS_FILE.exists()):
        infra.build(ctx)
    if args.fresh or args.refresh or not all((WORK / f"{n}.npy").exists() for n in R.NAMES):
        R.build(ctx)
    if args.fresh or args.refresh or not all((WORK / n).exists() for n in ("hex_large.npz", "hex_small.npz", "lake_levels.npy")):
        hexes.build()
    for picture in (relief, heights):
        if "relief" in args.only or not picture.OUT.exists():
            print(f"{picture.OUT.name}: {picture.build():,} bytes")
    if "levels" in args.only or not MANIFEST.exists():
        levels = [write_level(0, LARGE, classify("large", LARGE), np.arange(LARGE.size)), write_level(1, SMALL, classify("small", SMALL), small_cells())]
    else:
        levels = json.loads(MANIFEST.read_bytes())["levels"]
    manifest = {
        "version": 1, "built": utc_now(), "regions": ["", *REGIONS], "states": ["", *R.state_codes()], "cover": COVER, "relief": RELIEF, "fields": FIELDS, "levels": levels,
        "shade": relief.describe(), "heights": heights.describe(), "sources": credits(ctx) + infra.credits(), "extent": [geo.EXTENT.x0, geo.EXTENT.y0, geo.EXTENT.x1, geo.EXTENT.y1], "about": ABOUT,
    }
    # The list goes last: a reader never sees it before the files it names.
    atomic_write_bytes(MANIFEST, json.dumps(manifest, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    write_manifest()
    for level in levels:
        print(f"{level['file']}: {level['count']:,} hexagons in {len(level['chunks'])} chunks, {level['bytes']:,} bytes")


if __name__ == "__main__":
    main()
