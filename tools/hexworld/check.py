"""Test the terrain files against known facts.

    ./.venv/Scripts/python.exe -X utf8 tools/hexworld/check.py

The files are decoded the way ``frontend/src/map/engine/world.ts`` does it, so a pass here means the browser reads the same
values. Each check prints one line. The script ends with an error if any of them fails.
"""

from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter
from typing import Callable, Iterator

import geo
import numpy as np
import rules
from build import CITY, FIELDS, REGIONS
from geo import INSETS, LARGE, SMALL
from PIL import Image
from preview import FOLDER, read
from sources import BASE, ROOT

from barrel.core.taxonomy import STATE_TO_PADD, STATE_TO_SUBPADD  # noqa: E402

ENGINE = ROOT / "frontend" / "src" / "map" / "engine"
WATER = ("ocean", "shelf", "lake")
FOREST = ("deciduous", "evergreen", "mixed")
HIGH = ("mountains", "peaks")

# Places whose ground everybody can check on another map: name, longitude, latitude, level (0 = large hexagons, 1 = small), then
# what must be true there. "land" and "water" speak for themselves; a state also stands for its region.
PLACES = (
    # Cities stand on land, in their own state
    ("Houston", -95.37, 29.76, 1, {"state": "TX", "cover": "urban"}), ("Manhattan", -73.97, 40.78, 1, {"state": "NY", "cover": "urban"}),
    ("Chicago", -87.68, 41.85, 1, {"state": "IL", "cover": "urban"}), ("Los Angeles", -118.24, 34.05, 1, {"state": "CA", "cover": "urban"}),
    ("New Orleans", -90.08, 29.96, 1, {"state": "LA", "cover": "urban"}), ("Miami", -80.21, 25.79, 1, {"state": "FL", "cover": "urban"}),
    ("Seattle", -122.32, 47.61, 1, {"state": "WA", "cover": "urban"}), ("Boston", -71.09, 42.34, 1, {"state": "MA", "cover": "urban"}),
    ("Denver", -104.98, 39.74, 1, {"state": "CO", "cover": "urban"}), ("Philadelphia", -75.16, 39.97, 1, {"state": "PA", "cover": "urban"}),
    ("Detroit", -83.10, 42.37, 1, {"state": "MI", "cover": "urban"}), ("Washington", -77.02, 38.91, 1, {"state": "DC", "cover": "urban"}),
    ("Honolulu", -157.85, 21.33, 1, {"state": "HI"}), ("Anchorage", -149.85, 61.19, 1, {"state": "AK"}),
    ("Cushing", -96.77, 35.98, 1, {"state": "OK"}), ("Midland, Texas", -102.08, 32.00, 1, {"state": "TX", "relief": "flat"}),
    # Bays, sounds and river mouths are water
    ("Galveston Bay", -94.86, 29.52, 1, {"water": True}), ("Chesapeake Bay off the Potomac", -76.20, 38.00, 1, {"water": True}), ("Chesapeake Bay off the Potomac, large", -76.20, 38.00, 0, {"water": True}),
    ("Delaware Bay", -75.18, 39.08, 1, {"water": True}), ("Long Island Sound", -72.90, 41.10, 1, {"water": True}), ("Puget Sound off Seattle", -122.44, 47.62, 1, {"water": True}),
    ("San Francisco Bay", -122.25, 37.65, 1, {"water": True}), ("Mobile Bay", -88.00, 30.45, 1, {"water": True}), ("Lake Pontchartrain", -90.10, 30.18, 1, {"water": True}), ("Lake Pontchartrain, large", -90.10, 30.18, 0, {"water": True}),
    ("Mouth of the Columbia, offshore", -124.25, 46.23, 1, {"water": True}), ("Lower New York Bay", -74.05, 40.50, 1, {"water": True}),
    ("Gulf shelf off Cameron", -93.30, 29.30, 0, {"cover": "shelf"}), ("Perdido, deep Gulf", -94.90, 26.13, 0, {"cover": "ocean"}),
    # Land that reaches far into the water
    ("Long Island", -72.80, 40.88, 1, {"state": "NY"}), ("Long Island, large", -73.10, 40.85, 0, {"state": "NY"}), ("Arm of Cape Cod", -69.97, 41.92, 1, {"state": "MA"}), ("Cape Cod Bay", -70.25, 41.90, 1, {"water": True}),
    ("Delmarva", -75.50, 38.40, 0, {"land": True}), ("Mississippi delta at Venice", -89.35, 29.25, 1, {"state": "LA", "cover": "wetland"}), ("Florida Keys side of the Everglades", -80.85, 25.60, 1, {"state": "FL", "cover": "wetland"}),
    # Lakes
    ("Lake Michigan", -87.00, 43.00, 0, {"cover": "lake"}), ("Lake Superior", -87.50, 47.70, 0, {"cover": "lake"}), ("Lake Erie", -81.20, 42.20, 0, {"cover": "lake"}), ("Lake Ontario", -77.80, 43.60, 0, {"cover": "lake"}), ("Lake Huron", -82.40, 44.50, 0, {"cover": "lake"}),
    ("Great Salt Lake", -112.50, 41.15, 1, {"cover": "lake", "region": "P4"}), ("Great Salt Lake, large", -112.50, 41.15, 0, {"cover": "lake", "region": "P4"}), ("Lake Okeechobee", -80.83, 26.95, 1, {"cover": "lake", "region": "P1C"}),
    # Farmland, plains and wetland
    ("Central Valley at Fresno", -120.10, 36.55, 0, {"state": "CA", "cover": "crop", "relief": "flat"}), ("Sacramento Valley", -121.95, 39.25, 0, {"state": "CA", "cover": "crop", "relief": "flat"}),
    ("Mississippi alluvial plain", -90.70, 33.60, 0, {"state": "MS", "cover": "crop", "relief": "flat"}), ("Central Iowa", -93.80, 42.30, 0, {"state": "IA", "cover": "crop", "relief": "flat"}),
    ("Nebraska Sandhills", -101.50, 42.20, 0, {"state": "NE", "cover": "grass"}), ("Everglades, large", -80.80, 25.75, 0, {"state": "FL", "cover": "wetland", "relief": "flat"}),
    # Deserts
    ("Mojave", -115.60, 34.90, 0, {"state": "CA", "cover": "desert"}), ("Sonoran Desert", -113.70, 32.50, 0, {"state": "AZ", "cover": "desert"}), ("Bonneville Salt Flats", -113.80, 40.75, 1, {"state": "UT", "cover": "desert", "relief": "flat"}),
    # Hills, mountains and peaks
    ("Ridges of Pennsylvania", -77.30, 40.60, 0, {"state": "PA", "relief": ("hills", *HIGH)}), ("Smokies", -83.50, 35.60, 0, {"cover": FOREST, "relief": "mountains"}), ("Ozarks, Boston Mountains", -93.40, 35.80, 0, {"state": "AR", "cover": FOREST, "relief": ("hills", "mountains")}),
    ("Black Hills", -103.75, 44.10, 0, {"state": "SD", "cover": "evergreen", "relief": ("hills", "mountains")}), ("Sawatch Range, Colorado", -106.45, 39.12, 0, {"state": "CO", "relief": "peaks"}), ("Mount Rainier", -121.76, 46.85, 1, {"state": "WA", "relief": "peaks"}),
    ("Mount Whitney", -118.35, 36.58, 1, {"state": "CA", "relief": "peaks"}), ("Denali", -151.00, 63.07, 0, {"state": "AK", "relief": "peaks"}), ("Mauna Loa", -155.60, 19.48, 1, {"state": "HI", "relief": HIGH}),
    # Neighbours have height and relief only
    ("Vancouver", -123.00, 49.23, 0, {"cover": "foreign"}), ("Burnaby and Port Moody", -122.85, 49.27, 1, {"cover": "foreign"}), ("Ontario", -80.50, 43.50, 0, {"cover": "foreign"}), ("Monterrey", -100.30, 25.70, 0, {"cover": "foreign"}),
)


# Water that must join the open sea, and land that must join the mainland: name, longitude, latitude, level.
BAYS = (
    ("Puget Sound", -122.44, 47.62, 1), ("Admiralty Inlet", -122.70, 48.18, 0), ("San Francisco Bay", -122.25, 37.65, 1), ("Galveston Bay", -94.86, 29.52, 1), ("Corpus Christi Bay", -97.25, 27.79, 1), ("Matagorda Bay", -96.40, 28.55, 1),
    ("Mobile Bay", -88.00, 30.45, 1), ("Mobile Bay", -88.00, 30.45, 0), ("Tampa Bay", -82.57, 27.72, 1), ("Pamlico Sound", -76.00, 35.40, 1), ("Pamlico Sound", -76.00, 35.40, 0), ("Hampton Roads", -76.42, 36.95, 1),
    ("Chesapeake Bay at Annapolis", -76.42, 38.95, 1), ("Chesapeake Bay at Annapolis", -76.42, 38.95, 0), ("Delaware Bay", -75.18, 39.08, 1), ("Lower New York Bay", -74.05, 40.50, 1), ("Lower New York Bay", -74.05, 40.50, 0),
    ("Long Island Sound", -72.90, 41.10, 1), ("Long Island Sound", -72.85, 41.13, 0), ("Narragansett Bay", -71.36, 41.60, 1), ("Cape Cod Bay", -70.25, 41.90, 1),
)
PENINSULAS = (
    ("Arm of Cape Cod", -69.97, 41.92, 1), ("Mississippi delta at Venice", -89.35, 29.25, 1), ("Mississippi delta", -89.40, 29.20, 0), ("Delmarva at Cape Charles", -75.95, 37.25, 1), ("Everglades", -80.85, 25.60, 0), ("Olympic Peninsula", -124.20, 47.80, 0),
    ("Keweenaw", -88.20, 47.35, 1), ("Keweenaw", -88.20, 47.35, 0), ("Door", -87.20, 45.05, 1), ("Upper Peninsula of Michigan", -86.50, 46.30, 0), ("Thumb of Michigan", -82.90, 43.80, 0), ("Leelanau", -85.70, 45.00, 1),
)

# Land and inland water of each state in km2, as the Census Bureau publishes them: "State Area Measurements and Internal Point
# Coordinates", https://www.census.gov/geographies/reference-files/2010/geo/state-area.html, read on 2026-12-29.
PUBLISHED = {
    "AK": (1477953, 49997), "AL": (131171, 2740), "AR": (134771, 2961), "AZ": (294207, 1026), "CA": (403466, 7339),
    "CO": (268431, 1170), "CT": (12542, 443), "DC": (158, 19), "DE": (5047, 237), "FL": (138887, 13019), "GA": (148959, 3657),
    "HI": (16635, 109), "IA": (144669, 1077), "ID": (214045, 2398), "IL": (143793, 2124), "IN": (92789, 935),
    "KS": (211754, 1346), "KY": (102269, 2387), "LA": (111898, 11815), "MA": (20202, 1258), "MD": (25142, 1990),
    "ME": (79883, 5992), "MI": (146435, 5182), "MN": (206232, 12336), "MO": (178040, 2501), "MS": (121531, 1992),
    "MT": (376962, 3869), "NC": (125920, 10495), "ND": (178711, 4397), "NE": (198974, 1356), "NH": (23187, 849),
    "NJ": (19047, 1128), "NM": (314161, 757), "NV": (284332, 2048), "NY": (122057, 5151), "OH": (105829, 1227),
    "OK": (177660, 3377), "OR": (248608, 2766), "PA": (115883, 1459), "RI": (2678, 470), "SC": (77857, 2755),
    "SD": (196350, 3379), "TN": (106798, 2355), "TX": (676587, 14546), "UT": (212818, 7064), "VA": (102279, 3320),
    "VT": (23871, 1035), "WA": (172119, 4441), "WI": (140268, 5172), "WV": (62259, 497), "WY": (251470, 1864),
}


class Level:
    def __init__(self, number: int) -> None:
        self.manifest, self.grid, self.f = read(number)
        self.info, self.count = self.manifest["levels"][number], len(self.f["cell"])
        self.slot = np.full(self.grid.size + 1, -1)             # the extra last place answers for "outside the grid"
        self.slot[self.f["cell"]] = np.arange(self.count)
        self.cover = np.array(self.manifest["cover"])[self.f["cover"]]
        self.water = self.f["cover"] <= rules.C["lake"]

    def at(self, lon, lat) -> np.ndarray:
        """Place in the arrays of the hexagon under each point, or -1."""
        return self.slot[self.grid.cell_at(*geo.project(lon, lat))]

    def joined(self, start: np.ndarray, member: np.ndarray) -> np.ndarray:
        """Hexagons of one kind that a path of the same kind joins to the start."""
        near = self.slot[self.grid.neighbors[self.f["cell"]]]
        near[near < 0] = self.count
        reached = np.append(start & member, False)
        while True:
            more = member & ~reached[:-1] & reached[near].any(axis=1)
            if not more.any():
                return reached[:-1]
            reached[:-1] |= more

    def describe(self, i: int) -> dict:
        m, f = self.manifest, self.f
        return {"cover": m["cover"][f["cover"][i]], "relief": m["relief"][f["relief"][i]], "state": m["states"][f["state"][i]], "region": m["regions"][f["region"][i]], "elev": int(f["elev"][i])}


def region_of(state: str) -> str:
    return STATE_TO_SUBPADD.get(state) or STATE_TO_PADD[state]


# ---------------------------------------------------------------------------
# Coordinates and grids
# ---------------------------------------------------------------------------
def constants(_: list[Level]) -> str:
    """This folder and the browser must share every constant of the map plane."""
    text, world = (ENGINE / "geo.ts").read_text(encoding="utf-8"), (ENGINE / "world.ts").read_text(encoding="utf-8")
    numbers = lambda s: [float(v) for v in re.findall(r"-?\d+\.?\d*", s)]
    one = lambda pattern: numbers(re.search(pattern, text, re.S).group(1))
    assert one(r"EXTENT = \{ x0: (.*?) \}") == [-3100, 0, -450, 1, 3100, 1, 3650] and (geo.EXTENT.x0, geo.EXTENT.y0, geo.EXTENT.x1, geo.EXTENT.y1) == (-3100, -450, 3100, 3650), "extent"
    assert one(r"HEIGHT_SCALE = (\d+)") == [geo.HEIGHT_SCALE] and one(r"SEA_Z = (-[\d.]+)") == [geo.SEA_Z], "heights"
    insets = re.search(r"const INSETS.*?= \[\n(.*?)\n\];", text, re.S).group(1)
    for inset, rect, scale, source in zip(INSETS, re.findall(r"rect: \[(.*?)\]", insets), re.findall(r"scale: ([\d.]+),", insets), re.findall(r"source: \[(.*?)\]", insets), strict=True):
        assert numbers(rect) == list(inset.rect) and float(scale) == inset.scale and numbers(source) == list(inset.source), inset.id
    assert one(r"LARGE = new HexGrid\((.*?)\)") == [LARGE.radius] and LARGE.cols == int(np.ceil(6200 / LARGE.width)) + 1 and LARGE.rows == int(np.ceil(4100 / LARGE.rise)) + 1, "large grid"
    assert "SMALL = new HexGrid(8, 3 * LARGE.cols, 3 * LARGE.rows - 2)" in text and (SMALL.radius, SMALL.cols, SMALL.rows) == (8, 3 * LARGE.cols, 3 * LARGE.rows - 2), "small grid"
    names = lambda block: tuple(re.findall(r"(\w+): \d+", re.search(rf"{block} = \{{(.*?)\}}", world, re.S).group(1)))
    assert names("COVER") == rules.COVER and names("RELIEF") == rules.RELIEF, "names of cover or relief"
    return "extent, insets, grids, height scale, cover and relief names equal those in the browser"


def projection(_: list[Level]) -> str:
    points = json.loads((ENGINE / "geo.fixture.json").read_text(encoding="utf-8"))
    lon, lat, x, y = np.array([p[1:] for p in points], float).T
    px, py = geo.project(lon, lat)
    worst = np.hypot(px - x, py - y).max() * 1000
    assert worst < 1, f"off by {worst:.2f} m"
    # Three fixture points lie in the open Pacific that the insets cover, so they cannot come back.
    under = np.array([p[0] == "US" for p in points]) & np.any([geo.in_rect(i.rect, x, y) for i in INSETS], axis=0)
    back = np.hypot(*(np.array(geo.unproject(px, py)) - (lon, lat)))[~under].max()
    assert back < 1e-6, f"does not come back: {back} degrees"
    return f"{len(points)} fixture points, worst error {worst:.2f} m; {int((~under).sum())} go there and back"


def grids(_: list[Level]) -> str:
    for grid in (LARGE, SMALL):
        cells, n = np.arange(grid.size), grid.neighbors
        assert (grid.cell_at(*grid.centers) == cells).all(), "a cell is not under its own centre"
        for k in range(6):
            here = n[:, k] >= 0
            assert (n[n[here, k], (k + 3) % 6] == cells[here]).all(), f"neighbour {k} does not point back"
            cx, cy = grid.centers
            step = np.hypot(cx[n[here, k]] - cx[here], cy[n[here, k]] - cy[here])
            assert np.allclose(step, grid.width), "a neighbour is not next to its hexagon"
    x, y = LARGE.centers
    sx, sy = (c[SMALL.cell_at(x, y)] for c in SMALL.centers)
    assert np.hypot(sx - x, sy - y).max() < 1e-6, "a large hexagon has no small one on its centre"
    return "neighbours symmetrical on both grids, and a small hexagon sits on the centre of every large one"


# ---------------------------------------------------------------------------
# Files
# ---------------------------------------------------------------------------
def files(levels: list[Level]) -> str:
    m = levels[0].manifest
    assert [tuple(f) for f in m["fields"]] == list(FIELDS) and m["regions"] == ["", *REGIONS], "fields or regions"
    assert all(s["retrieved"] and s["licence"] and s["url"] for s in m["sources"]), "a source has no date, licence or link"
    wanted = {s["name"] for name in ("offshore_platforms", "oil_fields") for s in json.loads((BASE / "infra" / f"{name}.geojson").read_bytes())["sources"]}
    assert wanted <= {s["name"] for s in m["sources"]}, "the manifest leaves out a source of the platforms or oil fields"
    total = 0
    for level in levels:
        f, info, side = level.f, level.info, geo.CHUNK * (1 if level.info["level"] == 0 else 3)
        total += info["bytes"]
        assert len(np.unique(f["cell"])) == level.count and f["cell"].max() < level.grid.size, "a hexagon comes twice"
        at = 0
        for c in info["chunks"]:
            row, col = np.divmod(f["cell"][c["start"]:c["start"] + c["count"]].astype(int), level.grid.cols)
            assert c["start"] == at and (row // side == c["row"]).all() and (col // side == c["col"]).all(), "a hexagon is outside its chunk"
            at += c["count"]
        assert at == level.count, "chunks do not cover the file"
        assert (f["relief"][level.water] == 0).all() and (f["elev"][np.isin(level.cover, ("ocean", "shelf"))] < 0).all(), "water with relief, or sea above zero"
        ours = f["state"] > 0
        assert (ours == (f["region"] > 0)).all() and (f["state"][level.cover == "foreign"] == 0).all() and (f["state"][np.isin(level.cover, ("ocean", "shelf"))] == 0).all(), "state and region disagree"
        assert (level.cover[~ours & ~level.water] == "foreign").all(), "U.S. land without a state"
        # The coast bits must follow from the file alone, because the browser has nothing else. Only a hexagon on the rim of the stored area can differ.
        near = level.slot[level.grid.neighbors[f["cell"]]]
        wet = np.where(near >= 0, level.water[near], False)
        bits = np.where(level.water, 0, (wet << np.arange(6)).sum(axis=1))
        whole = (near >= 0).all(axis=1)
        assert (bits[whole] == f["coast"][whole]).all(), "coast bits disagree with the hexagons next door"
    # A large hexagon on the rim of the grid has corners outside it, so only the others can be tested.
    parts = geo.small_inside_large(np.arange(LARGE.size))
    held = levels[1].slot[parts[(parts >= 0).all(axis=1)]] >= 0
    assert (held[:, :7].any(axis=1) == held.all(axis=1)).all(), "a large hexagon is covered by small ones in part"
    for picture in (m["shade"], m["heights"]):
        with Image.open(FOLDER / picture["file"]) as image:
            assert image.size == (picture["width"], picture["height"]) and image.width * (geo.EXTENT.y1 - geo.EXTENT.y0) == image.height * (geo.EXTENT.x1 - geo.EXTENT.x0), f"{picture['file']} does not fit the map"
    assert total < 2_500_000, f"{total:,} bytes is over the limit"
    return f"{levels[0].count:,} large and {levels[1].count:,} small hexagons, {total:,} bytes, chunks, coast bits and states agree"


# ---------------------------------------------------------------------------
# Places
# ---------------------------------------------------------------------------
def problems(level: Level, i: int, wanted: dict) -> Iterator[str]:
    if i < 0:
        yield "no hexagon"
        return
    found = level.describe(i)
    wanted = dict(wanted)
    if "state" in wanted:
        wanted |= {"region": region_of(wanted["state"]), "land": True}
    for key, value in wanted.items():
        if key in ("water", "land"):
            ok = (found["cover"] in WATER) == (key == "water")
        else:
            ok = found[key] in ((value,) if isinstance(value, str) else value)
        if not ok:
            yield f"wanted {key} {value}, found {found}"


def places(levels: list[Level]) -> str:
    wrong = [f"{name}: {p}" for name, lon, lat, n, wanted in PLACES for p in problems(levels[n], int(levels[n].at(lon, lat)[0]), wanted)]
    assert not wrong, "\n    ".join(["", *wrong])
    return f"all {len(PLACES)} known places have the right ground, state and region"


def coasts(levels: list[Level]) -> str:
    """Bays must be open to the deep sea, and peninsulas must hang on the mainland."""
    wrong = []
    for level in levels:
        n = level.info["level"]
        sea = level.joined(level.cover == "ocean", np.isin(level.cover, ("ocean", "shelf")))
        kansas = np.arange(level.count) == level.at(-98.0, 38.5)[0]
        mainland = level.joined(kansas, ~level.water)
        for kind, spots, there in (("open to the sea", BAYS, sea), ("joined to the mainland", PENINSULAS, mainland)):
            wrong += [f"{name} at level {n} is not {kind}: {level.describe(i)}" for name, lon, lat, k in spots if k == n for i in [int(level.at(lon, lat)[0])] if not there[i]]
    assert not wrong, "\n    ".join(["", *wrong])
    return f"{len(BAYS)} bays are open to the sea and {len(PENINSULAS)} peninsulas hang on the mainland"


def cities(levels: list[Level]) -> str:
    """The map writes a city's name at its true place, so the ground there should be land, and land of the right region."""
    rows = [(f["properties"], f["geometry"]["coordinates"]) for f in json.loads((BASE / "base" / "cities.geojson").read_bytes())["features"]]
    rows = [(p, c) for p, c in rows if p["country"] == "USA" and p["population"] >= CITY]
    out = []
    for level in levels:
        n, found = level.info["level"], [level.describe(int(i)) for i in level.at(*np.array([c for _, c in rows]).T)]
        wet = [p for (p, _), f in zip(rows, found) if f["cover"] in WATER]
        away = [p["name"] for (p, _), f in zip(rows, found) if f["cover"] == "foreign" or (f["region"] and f["region"] != region_of(p["state"]))]
        # San Francisco stands at the edge of the small hexagon that is the Golden Gate, and the bay needs that way to the sea.
        assert {p["name"] for p in wet if p["market"]} == ({"San Francisco"} if n == 1 else set()), f"level {n}: a market city on water: {[p['name'] for p in wet if p['market']]}"
        assert len(wet) <= 0.02 * len(rows) and len(away) <= 0.005 * len(rows), f"level {n}: on water {[p['name'] for p in wet]}, in another region {away}"
        out.append(f"{len(wet)} on water and {len(away)} in the region next door at level {n}")
    return f"of {len(rows)} U.S. cities with {CITY:,} people or more, " + ", ".join(out)


def refineries(levels: list[Level]) -> str:
    with open(ROOT / "data" / "reference" / "refinery_locations.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    wrong, near = [], []
    for level in levels:
        n = level.info["level"]
        for r, i in zip(rows, level.at([float(r["lon"]) for r in rows], [float(r["lat"]) for r in rows])):
            found, home = level.describe(int(i)) if i >= 0 else {"cover": "no hexagon", "state": "", "region": ""}, r["state"]
            if found["cover"] in (*WATER, "foreign", "no hexagon"):
                wrong.append(f"{r['refinery_id']} at level {n} stands on {found['cover']}")
            elif n == 1 and found["state"] != home:
                wrong.append(f"{r['refinery_id']} at level 1: state {found['state']}, should be {home}")
            elif found["region"] != region_of(home):
                near.append(r["refinery_id"])
    # West Virginia is narrower than a large hexagon at Newell, so 99% of the hexagon there is Ohio.
    assert not wrong and near in ([], ["newell-wv"]), "\n    ".join(["", *wrong, f"wrong region on large hexagons: {near}"])
    return f"all {len(rows)} refineries stand on land at both levels, in the right state on small hexagons and in the right region on large ones (except {', '.join(near) or 'none'})"


def areas(levels: list[Level]) -> str:
    """Area of every region against the figures the Census Bureau publishes.

    A lake that is smaller than a hexagon is drawn as land. So the hexagons of a region, lakes included, must match its
    land and inland water together. Land alone is shown as well: there the small lakes make a region too large.
    """
    dry, whole = Counter(), Counter()
    for state, (land, inland) in PUBLISHED.items():
        dry[region_of(state)] += land
        whole[region_of(state)] += land + inland
    out, worst = [], 0.0
    for level in levels:
        f, m = level.f, level.manifest
        scale = np.array([{"AK": INSETS[0].scale, "HI": INSETS[1].scale}.get(s, 1.0) for s in m["states"]])
        size = level.grid.area / scale[f["state"]] ** 2
        off = {r: (size[f["region"] == k].sum() / whole[r] - 1, size[(f["region"] == k) & ~level.water].sum() / dry[r] - 1) for k, r in enumerate(m["regions"]) if r}
        worst = max(worst, *(abs(a) for a, _ in off.values()))
        out.append(f"\n      level {level.info['level']}: " + ", ".join(f"{r} {a:+.1%} ({b:+.1%})" for r, (a, b) in off.items()))
    text = "against published land and inland water, in brackets against land alone" + "".join(out)
    assert worst <= 0.03, text
    return text


def offshore(levels: list[Level]) -> str:
    features = json.loads((BASE / "infra" / "offshore_platforms.geojson").read_bytes())["features"]
    lon, lat = np.array([f["geometry"]["coordinates"] for f in features]).T
    x, y = geo.project(lon, lat)
    assert (geo.in_rect((geo.EXTENT.x0, geo.EXTENT.y0, geo.EXTENT.x1, geo.EXTENT.y1), x, y)).all(), "a platform is off the map"
    dry = {level.info["level"]: [features[k]["properties"]["name"] for k, i in enumerate(level.at(lon, lat)) if i >= 0 and not level.water[i]] for level in levels}
    deep = [f for f in features if f["properties"].get("floating")]
    assert len({f["properties"]["id"] for f in features}) == len(features) and not any(n in dry[0] + dry[1] for n in (f["properties"]["name"] for f in deep)), "a floating platform on land"
    assert len(dry[1]) <= 0.02 * len(features), f"{len(dry[1])} platforms on small land hexagons: {dry[1]}"
    return f"{len(features)} platforms, {len(deep)} of them floating; {len(dry[1])} near the shore touch a small land hexagon and {len(dry[0])} a large one"


def fields(_: list[Level]) -> str:
    features = json.loads((BASE / "infra" / "oil_fields.geojson").read_bytes())["features"]
    kinds = Counter(f["properties"]["kind"] for f in features)
    assert len({f["properties"]["id"] for f in features}) == len(features) and all(f["properties"]["states"] for f in features), "an outline has no state, or shares its number"
    by_name = {f["properties"]["name"]: set(f["properties"]["states"]) for f in features}
    for name, states in {"Bakken": {"ND", "MT"}, "Eagle Ford": {"TX"}, "Permian Basin": {"TX", "NM"}, "Marcellus": {"PA", "WV", "NY", "OH", "MD"}, "Niobrara (Denver)": {"CO", "WY", "NE"}, "San Joaquin Basin": {"CA"}}.items():
        assert by_name[name] == states, f"{name}: {by_name[name]}"
    return f"{kinds['play']} plays and {kinds['basin']} basins, each with its states"


CHECKS: tuple[Callable[[list[Level]], str], ...] = (constants, projection, grids, files, places, coasts, cities, refineries, areas, offshore, fields)


def main() -> int:
    levels, failed = [Level(0), Level(1)], 0
    for check in CHECKS:
        try:
            print(f"ok    {check.__name__}: {check(levels)}")
        except AssertionError as e:
            failed += 1
            print(f"FAIL  {check.__name__}: {e}")
    print(f"{len(CHECKS) - failed} of {len(CHECKS)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
