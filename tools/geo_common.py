"""Shared helpers for building the map geometry in ``data/geo``.

The browser draws the whole map from files in that folder. Nothing on the map comes
from a paid or keyed service. Each layer file has an entry in ``manifest.json`` that
records where it came from, its licence, its size and how accurate it is.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable
from urllib.parse import urlencode

import numpy as np
import orjson
import shapely
from shapely.geometry.base import BaseGeometry

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from barrel.config import get_settings  # noqa: E402
from barrel.store.raw import RawFile, RawStore, atomic_write_bytes, atomic_write_json, utc_now  # noqa: E402

log = logging.getLogger("barrel.geo")
GEO_DIR = get_settings().geo_dir
DECIMALS = 4                       # about 11 m north to south
CACHE_HOURS = 24 * 90              # map geometry changes rarely; --refresh asks the sources again

PUBLIC_DOMAIN_US = ("Public domain: a work of the United States government (17 U.S.C. 105). "
                    "Credit the agency.")


# ---------------------------------------------------------------------------
# What a layer is
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Credit:
    """Where data came from and the terms that apply to it."""

    source: str
    url: str
    licence: str
    vintage: str
    attribution: str = ""


@dataclass
class Layer:
    """One file for the browser, with everything the manifest needs to say about it."""

    id: str
    title: str
    path: str                      # relative to data/geo
    features: list[dict]
    credits: list[Credit]
    notes: str
    fields: dict[str, str]
    files: list[RawFile] = field(default_factory=list)
    checks: dict[str, object] = field(default_factory=dict)
    max_bytes: int | None = None


@dataclass
class Context:
    """What a build step needs: the download cache, and a note of every file the step read."""

    raw: RawStore
    refresh: bool = False
    used: dict[str, str] = field(default_factory=dict)       # "source/name": sha256

    def fetch(self, source: str, name: str, url: str, check: Callable[[bytes], None]) -> RawFile:
        """Download through RawStore, or reuse the cached copy when it is recent enough."""
        file = self.raw.fetch(source, name, url, check=check, max_age_hours=0 if self.refresh else CACHE_HOURS)
        self.used[f"{source}/{name}"] = file.sha256
        return file


# ---------------------------------------------------------------------------
# Content checks for downloads
# ---------------------------------------------------------------------------
def check_zip(data: bytes) -> None:
    if data[:4] != b"PK\x03\x04":
        raise ValueError("not a zip file")


def check_json(data: bytes) -> None:
    """ArcGIS and other services report errors inside a normal response, so look for them."""
    payload = json.loads(data)
    if isinstance(payload, dict) and payload.get("error"):
        raise ValueError(f"service returned an error: {str(payload['error'])[:200]}")


def check_csv(*columns: str) -> Callable[[bytes], None]:
    def check(data: bytes) -> None:
        header = data[:4000].decode("utf-8-sig", "replace").splitlines()[0]
        missing = [c for c in columns if c not in header]
        if missing:
            raise ValueError(f"missing columns: {', '.join(missing)}")

    return check


# ---------------------------------------------------------------------------
# ArcGIS feature services
# ---------------------------------------------------------------------------
def arcgis_features(ctx: Context, source: str, stem: str, layer_url: str, *, fields: str = "*", where: str = "1=1",
                    page: int = 1000, geometry: bool = True, precision: int = 5) -> tuple[list[dict], list[RawFile]]:
    """Every feature of an ArcGIS layer, as GeoJSON.

    Reads the service's own count first, then pages through the results in the order of the
    record number. Raises if the count differs or a record comes twice, so a partial download
    can never pass for a complete one.
    """
    base = f"{layer_url}/query?"
    about = ctx.fetch(source, f"{stem}_about.json", f"{layer_url}?f=json", check_json)
    service = json.loads(about.path.read_bytes())
    key, page = service["objectIdField"], min(page, service.get("maxRecordCount") or page)
    count_file = ctx.fetch(source, f"{stem}_count.json",
                           base + urlencode({"where": where, "returnCountOnly": "true", "f": "json"}), check_json)
    expected = int(json.loads(count_file.path.read_bytes())["count"])
    files, features = [about, count_file], []
    for number, offset in enumerate(range(0, max(expected, 1), page)):
        query = {"where": where, "outFields": fields, "outSR": 4326, "returnGeometry": str(geometry).lower(), "orderByFields": key,
                 "geometryPrecision": precision, "resultOffset": offset, "resultRecordCount": page, "f": "geojson"}
        f = ctx.fetch(source, f"{stem}_p{number:02d}.geojson", base + urlencode(query), check_json)
        files.append(f)
        features += json.loads(f.path.read_bytes()).get("features", [])
    if len(features) != expected or len({f["properties"].get(key, f.get("id")) for f in features}) != expected:
        raise ValueError(f"{stem}: received {len(features)} features, but the service counts {expected}, or some came twice")
    return features, files


# ---------------------------------------------------------------------------
# Geometry helpers
# ---------------------------------------------------------------------------
def to_mercator_degrees(xy: np.ndarray) -> np.ndarray:
    """Longitude and latitude to Web Mercator, scaled so one unit is one degree at the equator.

    Simplifying in this space removes detail evenly on screen, not evenly on the globe.
    """
    out = np.array(xy, dtype=float)
    lat = np.radians(np.clip(out[:, 1], -85.0, 85.0))
    out[:, 1] = np.degrees(np.log(np.tan(np.pi / 4 + lat / 2)))
    return out


def from_mercator_degrees(xy: np.ndarray) -> np.ndarray:
    out = np.array(xy, dtype=float)
    out[:, 1] = np.degrees(2 * np.arctan(np.exp(np.radians(out[:, 1]))) - np.pi / 2)
    return out


def rounded(geometry, decimals: int = DECIMALS):
    """Round every coordinate and drop vertices that collapse onto the one before.

    Neighbouring polygons hold identical vertices along a shared border, so they round
    to identical values and the border stays shared.
    """
    result = shapely.transform(geometry, lambda xy: np.round(xy, decimals))
    return shapely.remove_repeated_points(result)


def line_miles(geometry: BaseGeometry) -> float:
    """Length in statute miles on the WGS 84 ellipsoid."""
    from pyproj import Geod

    return abs(Geod(ellps="WGS84").geometry_length(geometry)) / 1609.344


def distance_km(lon1, lat1, lon2, lat2):
    """Great-circle distance. Works on numbers and on arrays."""
    p1, p2 = np.radians(lat1), np.radians(lat2)
    a = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(np.radians(np.subtract(lon2, lon1)) / 2) ** 2
    return 2 * 6371.0088 * np.arcsin(np.sqrt(a))


def slug(*parts: object) -> str:
    text = "-".join(str(p) for p in parts if p).lower()
    return "-".join("".join(c if c.isalnum() else " " for c in text).split())


def feature(geometry: BaseGeometry, properties: dict, fid: int | None = None) -> dict:
    """A GeoJSON feature. Empty properties are dropped to keep files small."""
    out: dict = {"type": "Feature"}
    if fid is not None:
        out["id"] = fid
    out["properties"] = {k: v for k, v in properties.items() if v is not None and v != ""}
    out["geometry"] = _geometry_json(geometry)
    return out


def _geometry_json(g: BaseGeometry) -> dict:
    kind = g.geom_type
    if kind == "Point":
        return {"type": kind, "coordinates": [g.x, g.y]}
    if kind == "LineString":
        return {"type": kind, "coordinates": shapely.get_coordinates(g).tolist()}
    if kind == "Polygon":
        return {"type": kind, "coordinates": _rings(g)}
    if kind == "MultiLineString":
        return {"type": kind, "coordinates": [shapely.get_coordinates(p).tolist() for p in g.geoms]}
    if kind == "MultiPolygon":
        return {"type": kind, "coordinates": [_rings(p) for p in g.geoms]}
    raise ValueError(f"cannot write geometry of type {kind}")


def _rings(polygon: BaseGeometry) -> list:
    # Outer rings run anticlockwise and holes clockwise, as the GeoJSON standard asks.
    polygon = shapely.geometry.polygon.orient(polygon, 1.0)
    return [shapely.get_coordinates(r).tolist() for r in (polygon.exterior, *polygon.interiors)]


# ---------------------------------------------------------------------------
# Writing layers and the manifest
# ---------------------------------------------------------------------------
def write_layer(layer: Layer) -> dict:
    """Write one GeoJSON file and return its manifest entry."""
    if not layer.features:
        raise ValueError(f"{layer.id}: no features to write")
    bbox = _bbox(layer.features)
    if not (-180 <= bbox[0] <= bbox[2] <= 180 and -90 <= bbox[1] <= bbox[3] <= 90):       # also catches infinity and not-a-number
        raise ValueError(f"{layer.id}: coordinates fall outside the world: {bbox}")
    payload = orjson.dumps({"type": "FeatureCollection", "features": layer.features})
    if layer.max_bytes and len(payload) > layer.max_bytes:
        raise ValueError(f"{layer.id}: {len(payload):,} bytes is over the limit of {layer.max_bytes:,}")
    atomic_write_bytes(GEO_DIR / layer.path, payload)
    kinds = sorted({f["geometry"]["type"].removeprefix("Multi") for f in layer.features})
    return manifest_entry(
        id=layer.id, title=layer.title, path=layer.path, geometry_type=kinds[0] if len(kinds) == 1 else kinds,
        feature_count=len(layer.features), size=len(payload), credits=layer.credits, files=layer.files,
        notes=layer.notes, fields=layer.fields, checks=layer.checks, format="geojson",
        sha256=hashlib.sha256(payload).hexdigest(), bbox=bbox,
    )


def manifest_entry(*, id: str, title: str, path: str, geometry_type, feature_count: int, size: int,
                   credits: Iterable[Credit], files: Iterable[RawFile], notes: str, fields: dict, checks: dict,
                   format: str, **extra) -> dict:
    credits, files = list(credits), list(files)
    return {
        "id": id, "title": title, "path": path, "format": format, "geometry_type": geometry_type,
        "feature_count": feature_count, "bytes": size,
        "source": "; ".join(c.source for c in credits), "source_url": credits[0].url,
        "licence": _joined_terms(credits),
        "attribution": "; ".join(dict.fromkeys(c.attribution for c in credits if c.attribution)),
        "vintage": "; ".join(dict.fromkeys(c.vintage for c in credits if c.vintage)),
        "retrieved": max((f.retrieved_at[:10] for f in files), default=utc_now()[:10]),
        "notes": notes, "fields": fields, "checks": checks,
        "sources": [{"source": c.source, "url": c.url, "licence": c.licence, "vintage": c.vintage} for c in credits],
        **extra,
    }


def _joined_terms(credits: list[Credit]) -> str:
    """The terms of every source, with shared wording said once."""
    parts = dict.fromkeys(c.licence.removeprefix(PUBLIC_DOMAIN_US).strip() for c in credits)
    shared = PUBLIC_DOMAIN_US if any(c.licence.startswith(PUBLIC_DOMAIN_US) for c in credits) else ""
    return " ".join(p for p in (shared, *parts) if p)


def _bbox(features: list[dict]) -> list[float]:
    low, high = [math.inf, math.inf], [-math.inf, -math.inf]

    def walk(c):
        if isinstance(c[0], (int, float)):
            for i in (0, 1):
                low[i], high[i] = min(low[i], c[i]), max(high[i], c[i])
        else:
            for part in c:
                walk(part)

    for f in features:
        walk(f["geometry"]["coordinates"])
    return [round(v, 4) for v in (*low, *high)]


__all__ = ["Context", "Credit", "Layer", "RawFile", "RawStore", "atomic_write_bytes", "atomic_write_json", "get_settings", "utc_now"]
