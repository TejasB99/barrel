"""Coordinates of Hex World: one flat plane in km, x east and y north.

This file holds the same constants as ``frontend/src/map/engine/geo.ts``. Change both together. ``check.py`` compares
them, and compares the projection with the points in ``geo.fixture.json``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import cached_property

import numpy as np
from pyproj import Proj

SQRT3 = math.sqrt(3)


def albers(lat0: float, lon0: float, sp1: float, sp2: float) -> Proj:
    # Written out, not asked for by EPSG number, so that PROJ never adds a datum shift that the browser does not make.
    return Proj(f"+proj=aea +lat_0={lat0} +lon_0={lon0} +lat_1={sp1} +lat_2={sp2} +ellps=GRS80 +units=km +no_defs")


LOWER_48 = albers(23, -96, 29.5, 45.5)         # EPSG:5070


@dataclass(frozen=True)
class Inset:
    """A part of the country drawn in its own frame, at its own size."""

    id: str
    rect: tuple[float, float, float, float]    # frame on the map plane: x0, y0, x1, y1
    scale: float
    source: tuple[float, float]                # point of the inset's own projection at the middle of the frame
    projection: Proj

    @property
    def middle(self) -> tuple[float, float]:
        x0, y0, x1, y1 = self.rect
        return (x0 + x1) / 2, (y0 + y1) / 2

    def contains(self, lon, lat):
        lon, lat = np.asarray(lon), np.asarray(lat)
        if self.id == "AK":
            return (lat > 50) & ((lon < -129.5) | (lon > 170))
        return (lat < 23.5) & (lon < -153) & (lon > -162)

    def forward(self, lon, lat):
        (mx, my), (sx, sy) = self.middle, self.source
        x, y = self.projection(np.asarray(lon, float), np.asarray(lat, float))
        return mx + (x - sx) * self.scale, my + (y - sy) * self.scale

    def inverse(self, x, y):
        (mx, my), (sx, sy) = self.middle, self.source
        return self.projection(sx + (np.asarray(x, float) - mx) / self.scale, sy + (np.asarray(y, float) - my) / self.scale, inverse=True)


INSETS = (
    Inset("AK", (-3060, 250, -2280, 870), 0.3, (200, 1400), albers(50, -154, 55, 65)),
    Inset("HI", (-3060, -310, -2280, 190), 1.15, (-60, 830), albers(13, -157, 8, 18)),
)


def in_rect(rect, x, y):
    x0, y0, x1, y1 = rect
    return (x >= x0) & (x <= x1) & (y >= y0) & (y <= y1)


def project(lon, lat) -> tuple[np.ndarray, np.ndarray]:
    """Longitude and latitude to the map plane. Alaska and Hawaii land in their insets."""
    lon, lat = np.atleast_1d(np.asarray(lon, float)), np.atleast_1d(np.asarray(lat, float))
    x, y = LOWER_48(lon, lat)
    for inset in INSETS:
        here = inset.contains(lon, lat)
        if here.any():
            x[here], y[here] = inset.forward(lon[here], lat[here])
    return x, y


def unproject(x, y) -> tuple[np.ndarray, np.ndarray]:
    """The map plane back to longitude and latitude."""
    x, y = np.atleast_1d(np.asarray(x, float)), np.atleast_1d(np.asarray(y, float))
    lon, lat = LOWER_48(x, y, inverse=True)
    for inset in INSETS:
        here = in_rect(inset.rect, x, y)
        if here.any():
            lon[here], lat[here] = inset.inverse(x[here], y[here])
    return lon, lat


@dataclass(frozen=True)
class Extent:
    """The whole drawn world, in km."""

    x0: float = -3100
    y0: float = -450
    x1: float = 3100
    y1: float = 3650


EXTENT = Extent()
HEIGHT_SCALE = 8
SEA_Z = -1.2


@dataclass(frozen=True)
class HexGrid:
    """Pointy-top hexagons in rows; odd rows shift right by half a hexagon. Row 0 is the southernmost row."""

    radius: float
    cols: int
    rows: int

    @property
    def width(self) -> float:
        return SQRT3 * self.radius

    @property
    def rise(self) -> float:
        return 1.5 * self.radius

    @property
    def size(self) -> int:
        return self.cols * self.rows

    @property
    def area(self) -> float:
        return 1.5 * SQRT3 * self.radius**2

    @cached_property
    def centers(self) -> tuple[np.ndarray, np.ndarray]:
        row, col = np.divmod(np.arange(self.size), self.cols)
        return EXTENT.x0 + self.width * (col + 0.5 * (row & 1)), EXTENT.y0 + self.rise * row

    def cell_at(self, x, y) -> np.ndarray:
        """Cell holding each point, or -1 outside the grid."""
        px, py = np.asarray(x, float) - EXTENT.x0, np.asarray(y, float) - EXTENT.y0
        cx, cz = (SQRT3 / 3 * px - py / 3) / self.radius, (2 / 3 * py) / self.radius
        cy = -cx - cz
        # floor(v + 0.5) is what Math.round does. NumPy's own rounding sends halves to the even number.
        rx, ry, rz = np.floor(cx + 0.5), np.floor(cy + 0.5), np.floor(cz + 0.5)
        dx, dy, dz = np.abs(rx - cx), np.abs(ry - cy), np.abs(rz - cz)
        first = (dx > dy) & (dx > dz)
        rx = np.where(first, -ry - rz, rx)
        rz = np.where(~first & (dy <= dz), -rx - ry, rz)
        row, col = rz.astype(np.int64), (rx + (rz - np.mod(rz, 2)) / 2).astype(np.int64)
        inside = (col >= 0) & (col < self.cols) & (row >= 0) & (row < self.rows)
        return np.where(inside, row * self.cols + col, -1)

    @cached_property
    def neighbors(self) -> np.ndarray:
        """The six neighbours of every cell, anticlockwise from the east; -1 where the grid ends."""
        row, col = np.divmod(np.arange(self.size), self.cols)
        odd = row & 1
        steps = ((col + 1, row), (col + odd, row + 1), (col + odd - 1, row + 1), (col - 1, row), (col + odd - 1, row - 1), (col + odd, row - 1))
        return np.stack([np.where((c >= 0) & (c < self.cols) & (r >= 0) & (r < self.rows), r * self.cols + c, -1) for c, r in steps], axis=1)


LARGE = HexGrid(24, 151, 115)
SMALL = HexGrid(8, 453, 343)
#: Large hexagons along each side of a chunk. Files list hexagons chunk by chunk, so the browser can skip what is out of view.
CHUNK = 12


def small_inside_large(cell: np.ndarray) -> np.ndarray:
    """The 13 small hexagons that together cover each large one: its centre, the six around it, and one on each corner."""
    row, col = np.divmod(np.asarray(cell), LARGE.cols)
    x, y = EXTENT.x0 + LARGE.width * (col + 0.5 * (row & 1)), EXTENT.y0 + LARGE.rise * row
    turns = np.radians(np.arange(6) * 60)
    dx = np.concatenate([[0], SMALL.width * np.cos(turns), LARGE.radius * np.cos(turns + math.pi / 6)])
    dy = np.concatenate([[0], SMALL.width * np.sin(turns), LARGE.radius * np.sin(turns + math.pi / 6)])
    return SMALL.cell_at(x[..., None] + dx, y[..., None] + dy)
