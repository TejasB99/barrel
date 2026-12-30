"""What the measurements mean: land or water, ground cover, relief, region. Every limit of the terrain is in this file."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import shores
from geo import HexGrid
from hexes import CLASSES

#: Order of the names is the contract with ``COVER`` and ``RELIEF`` in ``frontend/src/map/engine/world.ts``.
COVER = ("none", "ocean", "shelf", "lake", "crop", "grass", "shrub", "desert", "deciduous", "evergreen", "mixed", "wetland", "urban", "ice", "foreign")
RELIEF = ("flat", "hills", "mountains", "peaks")
C = {name: i for i, name in enumerate(COVER)}

LAND_SHARE = 0.5
DRY_SHARE = 0.3                    # enough inside the official coast, so that the marshes of Louisiana stay land
PLACE_SHARE = 0.2                  # enough where a petroleum port or a city stands. A refinery always keeps its ground.
HOME_SHARE = 0.1                   # from this share, such a place wins its hexagon for its own country, and a refinery for its region
SHELF_DEPTH = -200                 # metres; the usual edge of the continental shelf
TIDE = 2                           # metres. Water inside the coast on land this low is a bay, not a lake
# Open land is desert when this much of its surface is bare, in percent. The Mojave has 76, the Sonoran 77 and Death Valley 84;
# sagebrush in Idaho has 17, Wyoming's Red Desert 44 and the Permian Basin 49.
DESERT_BARE = 60


@dataclass(frozen=True)
class Limits:
    """Limits that depend on the size of the hexagon."""

    tip: float                     # land share that is enough for the last hexagon of a peninsula
    urban: float                   # developed share of the land
    hills: float                   # metres of local relief at the middle of the hexagon's land
    mountains: float


# Local relief on large hexagons, in metres: Flint Hills 60, Cumberland Plateau 77, Missouri Ozarks 94, Wisconsin's Driftless
# Area 138, Berkshires 243, Black Hills 262, Pennsylvania's ridges 285, Smokies 628.
LIMITS = {"large": Limits(0.3, 0.14, 85, 250), "small": Limits(0.2, 0.25, 85, 250)}


# Height in metres where trees stop, by latitude: New Mexico, the San Juans, the Front Range, the Tetons, Glacier, Banff.
# In the far north the line is set higher than the trees, so that only the great ranges count as peaks.
TREELINE = ((36, 38, 40, 43.5, 48.7, 51.2, 61, 63), (3600, 3600, 3450, 3050, 2150, 2250, 1550, 1450))
# Trees stop about 450 m lower in the wet ranges west of this line: longitude by latitude, from the Sierra Nevada to the Coast Mountains.
WET_WEST = ((36, 40, 47, 50, 54), (-117.8, -119.5, -120.2, -122, -127))


def treeline(lon: np.ndarray, lat: np.ndarray) -> np.ndarray:
    line = np.interp(lat, *TREELINE) - 450 * ((lon < np.interp(lat, *WET_WEST)) & (lat < 54))
    return np.where(lat < 25, np.inf, line)                                   # Hawaii has no lasting snow


def share_of(counts: np.ndarray, *codes: int) -> np.ndarray:
    return counts[:, [CLASSES.index(c) for c in codes]].sum(axis=1).astype(float)


def is_land(grid: HexGrid, data: dict, refinery: np.ndarray, place: np.ndarray, limits: Limits) -> np.ndarray:
    """Land or water. ``place`` marks the hexagons with a petroleum port or a city.

    The Census outlines of the states take in many bays and lakes, Pontchartrain among them. The land cover shows them as
    open water, so a hexagon that is half open water is water here. ``shores.py`` then looks after narrow shapes.
    """
    pixels = np.maximum(data["pixels"], 1)
    ours, foreign = data["states"].sum(axis=1) / pixels, data["foreign"] / pixels
    outline, open_water = ours + foreign, share_of(data["cover"], 11) / pixels
    dry = outline - open_water
    refinery, place = refinery & (ours > 0), place & (dry >= PLACE_SHARE)
    land = ((outline >= LAND_SHARE) & (open_water < 1 - LAND_SHARE) & (dry >= DRY_SHARE)) | refinery | place
    return shores.refine(grid, land, outline, dry, refinery, place, limits.tip)


def is_ours(data: dict, land: np.ndarray, claimed: np.ndarray) -> np.ndarray:
    """Land of the United States. ``claimed`` marks the hexagons with one of its refineries, petroleum ports or cities."""
    ours, foreign = data["states"].sum(axis=1), data["foreign"]
    return land & ((ours >= foreign) | claimed & (ours >= HOME_SHARE * data["pixels"]))


def is_lake(grid: HexGrid, data: dict, land: np.ndarray) -> np.ndarray:
    """Water that is not part of the sea: the lakes of the base map, open water inside the coast that lies above the tide, and
    water with no way out to the sea on the map, such as Lake Pontchartrain."""
    named, inside = data["lake"].astype(float), share_of(data["cover"], 11)
    inside = np.where((named > 0) | (data["low"] > TIDE), inside, 0)
    lake = ~land & (named + inside > 0) & (named + inside >= data["sea"])
    return lake | shores.closed_in(grid, ~land & ~lake)


def cover_of(data: dict, lon: np.ndarray, lat: np.ndarray, limits: Limits) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Dominant ground cover after grouping, with the forest and the developed share of the land."""
    counts = data["cover"]
    seen = counts[:, 2:].sum(axis=1).astype(float)                            # leaves out no-data and open water
    share = lambda *codes: share_of(counts, *codes) / np.maximum(seen, 1)
    forest, urban = share(41, 42, 43), share(22, 23, 24)
    groups = np.stack([forest, share(81, 82), share(71, 72, 73, 74), share(51, 52), share(90, 95), share(31), share(12)], axis=1)
    trees = np.array([C["deciduous"], C["evergreen"], C["mixed"]])[np.stack([share(c) for c in (41, 42, 43)], axis=1).argmax(axis=1)]
    # Planted land is one group. Where hay and pasture outweigh crops, it looks like grass.
    planted = np.where(share(82) >= share(81), C["crop"], C["grass"])
    # Bare rock and thin turf high in the mountains, or in the far north, are not a desert.
    cold = (lat > 50) | (data["high"] >= treeline(lon, lat))
    dry = (data["bare"] >= DESERT_BARE) & ~cold
    rock = np.where(cold, np.where(share(12) > 0.1, C["ice"], C["shrub"]), C["desert"])
    choice = np.stack([trees, planted, np.where(dry, C["desert"], C["grass"]), np.where(dry, C["desert"], C["shrub"]), np.full(len(seen), C["wetland"]), rock, np.full(len(seen), C["ice"])], axis=1)
    out = np.take_along_axis(choice, groups.argmax(axis=1)[:, None], axis=1)[:, 0]
    out[urban >= limits.urban] = C["urban"]
    out[seen == 0] = C["wetland"]                                             # only shore islets and marsh have no classified ground
    return out, forest, urban


def relief_of(data: dict, lon: np.ndarray, lat: np.ndarray, limits: Limits) -> np.ndarray:
    """Flat, hills, mountains or peaks.

    The measure is the local relief at the middle of the hexagon's land: half of the land is rougher, half is smoother.
    A valley floor with a range along one side therefore stays a valley floor, with no special case.

    Peaks are mountains above the trees: a tenth of the land, or one summit that stands far above, such as Rainier.
    """
    local, line = data["local"], treeline(lon, lat)
    out = np.zeros(len(local), np.uint8)
    out[local >= limits.hills] = 1
    out[local >= limits.mountains] = 2
    out[(out == 2) & ((data["high"] >= line) | (data["top"] >= line + 500))] = 3
    return out
