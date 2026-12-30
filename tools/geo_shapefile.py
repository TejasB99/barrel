"""A small reader for zipped shapefiles.

The project has no GIS file library, and the map needs only points, lines and
polygons from trusted agencies. This reader covers exactly that. It can skip records
before reading their geometry, which keeps memory use low.
"""

from __future__ import annotations

import io
import struct
import zipfile
from pathlib import Path
from typing import Callable, Iterator

import numpy as np
import shapely
from shapely.geometry import LineString, MultiLineString, MultiPolygon, Point, Polygon
from shapely.geometry.base import BaseGeometry

POINT, POLYLINE, POLYGON = {1, 11, 21}, {3, 13, 23}, {5, 15, 25}


def read_zip(path: Path, keep: Callable[[dict], bool] | None = None) -> Iterator[tuple[dict, BaseGeometry]]:
    """Attributes and geometry of each record. ``keep`` receives the attributes and decides."""
    with zipfile.ZipFile(path) as z:
        names = {Path(n).suffix.lower(): n for n in z.namelist()}
        encoding = z.read(names[".cpg"]).decode("ascii", "ignore").strip() if ".cpg" in names else "utf-8"
        rows = _read_dbf(z.read(names[".dbf"]), encoding or "utf-8")
        shp = z.read(names[".shp"])
    position = 100
    for row in rows:
        _, words = struct.unpack(">ii", shp[position:position + 8])
        start, position = position + 8, position + 8 + words * 2
        if keep is None or keep(row):
            geometry = _parse(shp, start)
            if geometry is not None:
                yield row, geometry


def _read_dbf(data: bytes, encoding: str) -> list[dict]:
    count, header, width = struct.unpack("<IHH", data[4:12])
    columns, position = [], 32
    while data[position] != 0x0D:
        name = data[position:position + 11].split(b"\0")[0].decode("ascii", "replace")
        columns.append((name, chr(data[position + 11]), data[position + 16]))
        position += 32
    stream, rows = io.BytesIO(data), []
    stream.seek(header)
    for _ in range(count):
        record, at, row = stream.read(width), 1, {}
        for name, kind, size in columns:
            text = record[at:at + size].decode(encoding, "replace").strip(" \0")
            at += size
            row[name] = _number(text) if kind in "NF" else text
        rows.append(row)
    return rows


def _number(text: str) -> int | float | None:
    if not text or text.startswith("*"):
        return None
    return float(text) if any(c in text for c in ".eE") else int(text)


def _parse(shp: bytes, start: int) -> BaseGeometry | None:
    kind = struct.unpack_from("<i", shp, start)[0]
    if kind in POINT:
        return Point(struct.unpack_from("<2d", shp, start + 4))
    if kind not in POLYLINE | POLYGON:
        return None
    parts, points = struct.unpack_from("<2i", shp, start + 36)
    offsets = [*struct.unpack_from(f"<{parts}i", shp, start + 44), points]
    xy = np.frombuffer(shp, dtype="<f8", count=points * 2, offset=start + 44 + 4 * parts).reshape(-1, 2)
    pieces = [xy[a:b] for a, b in zip(offsets, offsets[1:])]
    if kind in POLYLINE:
        lines = [LineString(p) for p in pieces if len(p) > 1]
        return lines[0] if len(lines) == 1 else MultiLineString(lines)
    return _polygon([p for p in pieces if len(p) > 3])


def _polygon(rings: list[np.ndarray]) -> BaseGeometry:
    """Shapefiles list rings in any order: outer rings run clockwise, holes anticlockwise."""
    outers, holes = [], []
    for ring in rings:
        x, y = ring[:, 0], ring[:, 1]
        area = float(np.dot(x[:-1], y[1:]) - np.dot(x[1:], y[:-1]))
        (outers if area < 0 else holes).append(ring)
    if not outers:                       # some files store a single ring the wrong way round
        outers, holes = holes, []
    shells = [Polygon(r) for r in outers]
    inside: list[list[np.ndarray]] = [[] for _ in shells]
    for hole in holes:
        point = Point(hole[0])
        owners = [i for i, s in enumerate(shells) if s.intersects(point)]
        if owners:
            inside[min(owners, key=lambda i: shells[i].area)].append(hole)
    built = [Polygon(o, h) if h else s for o, h, s in zip(outers, inside, shells)]
    built = [p if p.is_valid else shapely.make_valid(p) for p in built]
    polygons = [q for p in built for q in getattr(p, "geoms", [p]) if q.geom_type == "Polygon"]
    return polygons[0] if len(polygons) == 1 else MultiPolygon(polygons)
