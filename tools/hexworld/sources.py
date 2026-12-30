"""Where the terrain comes from: downloads, credits and licences.

Every source is a work of the United States government or Natural Earth, all in the public domain, and none needs a
key. Files are stored as downloaded in ``data/raw/hexworld``. Heights reuse the tiles that ``tools/geo_terrain.py``
keeps in ``data/raw/aws_terrain``.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "backend")]

from geo_base import CENSUS  # noqa: E402
from geo_common import PUBLIC_DOMAIN_US, Context, RawStore  # noqa: E402
from geo_editions import of_natural_earth  # noqa: E402
from geo_terrain import ATTRIBUTION, CREDIT  # noqa: E402

FOLDER = "hexworld"
WORK = ROOT / "data" / "work" / "hexworld"      # rasters that can be rebuilt at any time
BASE = ROOT / "data" / "geo"


def context(refresh: bool = False) -> Context:
    return Context(RawStore(), refresh=refresh)


# ---------------------------------------------------------------------------
# Land cover
# ---------------------------------------------------------------------------
MRLC = "https://www.mrlc.gov/geoserver/ows?service=WCS&version=2.0.1&request=GetCoverage&format=image/tiff&geotiff:compression=Deflate"
NEAREST = "http://www.opengis.net/def/interpolation/OGC/1/nearest-neighbor"


@dataclass(frozen=True)
class LandCover:
    """One coverage of the National Land Cover Database, resampled by the server.

    Each pixel holds the class of the one 30 m cell at its middle, so classes are never averaged.
    """

    area: str                       # "US", "AK" or "HI"
    coverage: str
    name: str
    cols: int
    rows: int
    lat0: float                     # origin of the coverage's own Albers projection
    page: str
    citation: str

    @property
    def url(self) -> str:
        return f"{MRLC}&coverageId={self.coverage}&scalesize=i({self.cols}),j({self.rows})&interpolation={NEAREST}"


LAND_COVER = (
    LandCover("US", "mrlc_download__NLCD_2021_Land_Cover_L48", "nlcd_2021_lower48_1km.tif", 4836, 3133, 23,
              "https://www.mrlc.gov/data/nlcd-2021-land-cover-conus", "Dewitz, J., 2023, National Land Cover Database (NLCD) 2021 Products, https://doi.org/10.5066/P9JZ7AO3"),
    LandCover("AK", "mrlc_download__NLCD_2016_Land_Cover_AK", "nlcd_2016_alaska_1500m.tif", 2485, 1357, 50,
              "https://www.mrlc.gov/data/nlcd-2016-land-cover-alaska", "Dewitz, J., 2019, National Land Cover Database (NLCD) 2016 Products, https://doi.org/10.5066/P96HHBIE"),
    LandCover("HI", "mrlc_download__NLCD_2001_Land_Cover_HI", "nlcd_2001_hawaii_500m.tif", 1166, 757, 3,
              "https://www.mrlc.gov/data/nlcd-2001-land-cover-hawaii", "U.S. Geological Survey, National Land Cover Database (NLCD) 2001 Land Cover, Hawaii"),
)


# Bare ground as a share of the surface, for the open land of the West. It tells desert from sagebrush, which share one class
# in the land cover. The newer request form fails on the server for this yearly series, so this one uses the older form.
BARE_BOX = (-15010687.9, 2509009.5, -9745027.9, 6926419.5)          # Web Mercator metres: west, south, east, north
BARE_NAME = "rcmap_2025_bare_ground.tif"
BARE_URL = ("https://www.mrlc.gov/geoserver/wcs?service=WCS&version=1.0.0&request=GetCoverage&coverage=mrlc_bare_westernconus_year_data:bare_westernconus_year_data"
            f"&crs=EPSG:3857&bbox={','.join(map(str, BARE_BOX))}&width=3510&height=2945&format=GeoTIFF&time=2025-01-01T00:00:00.000Z")
BARE_CITATION = ("Rigge, M., Bunde, B., and Postma, K., 2026, Rangeland Condition Monitoring Assessment and Projection (RCMAP) Fractional Component Time-Series Across Western North America "
                 "from 1985-2025: U.S. Geological Survey data release, https://doi.org/10.5066/P138CYEL")
BARE_NONE = 101


def check_tiff(data: bytes) -> None:
    if data[:4] not in (b"II*\x00", b"MM\x00*", b"II+\x00"):
        raise ValueError(f"not a TIFF image: {data[:200]!r}")


@dataclass
class Grid:
    """A raster with straight axes, in km. Row 0 is the northernmost."""

    values: np.ndarray
    x0: float
    y0: float
    dx: float
    dy: float

    def at(self, x: np.ndarray, y: np.ndarray, outside: int = 0) -> np.ndarray:
        col, row = np.floor((x - self.x0) / self.dx).astype(np.int32), np.floor((y - self.y0) / self.dy).astype(np.int32)
        inside = (col >= 0) & (col < self.values.shape[1]) & (row >= 0) & (row < self.values.shape[0])
        out = np.full(col.shape, outside, self.values.dtype)
        out[inside] = self.values[row[inside], col[inside]]
        return out


def read_grid(path: Path) -> Grid:
    with Image.open(path) as image:
        dx, _, _, x0, _, dy, _, y0 = image.tag_v2[34264][:8]        # GeoTIFF's position and pixel size, in metres
        return Grid(np.array(image), x0 / 1000, y0 / 1000, dx / 1000, dy / 1000)


def land_cover(ctx: Context) -> dict[str, tuple[LandCover, Grid]]:
    return {c.area: (c, read_grid(ctx.fetch(FOLDER, c.name, c.url, check_tiff).path)) for c in LAND_COVER}


def bare_ground(ctx: Context) -> Grid:
    return read_grid(ctx.fetch(FOLDER, BARE_NAME, BARE_URL, check_tiff).path)


# ---------------------------------------------------------------------------
# Credits for the manifest
# ---------------------------------------------------------------------------
def credits(ctx: Context) -> list[dict]:
    def day(source: str, name: str) -> str:
        file = ctx.raw.cached(source, name)
        return file.retrieved_at[:10] if file else ""

    earth = [f for n in ("ne_10m_lakes.zip", "ne_10m_admin_1_states_provinces.zip", "ne_50m_admin_0_countries_lakes.zip") if (f := ctx.raw.cached("geo_natural_earth", n))]
    covers = [{"name": f"National Land Cover Database: {c.coverage.removeprefix('mrlc_download__').replace('_', ' ')}", "publisher": "U.S. Geological Survey, Multi-Resolution Land Characteristics Consortium",
               "url": c.page, "licence": PUBLIC_DOMAIN_US, "vintage": f"Land cover of {c.name.split('_')[1]}", "retrieved": day(FOLDER, c.name), "citation": c.citation, "download": c.url} for c in LAND_COVER]
    return covers + [
        {"name": "Rangeland Condition Monitoring Assessment and Projection (RCMAP): bare ground, 2025", "publisher": "U.S. Geological Survey, Multi-Resolution Land Characteristics Consortium",
         "url": "https://www.mrlc.gov/data/type/rcmap-time-series-cover", "licence": PUBLIC_DOMAIN_US, "vintage": f"Bare ground of {BARE_NAME.split('_')[1]}", "retrieved": day(FOLDER, BARE_NAME), "citation": BARE_CITATION, "download": BARE_URL},
        {"name": "Terrain Tiles on AWS Open Data: SRTM, GMTED2010 and ETOPO1 heights and depths", "publisher": "U.S. Geological Survey, NASA and NOAA; tiles by Mapzen",
         "url": "https://registry.opendata.aws/terrain-tiles/", "licence": "Public domain: every tile used here names only SRTM, GMTED2010 and ETOPO1 as its sources.",
         "vintage": CREDIT.vintage, "retrieved": day("aws_terrain/7/30", "49.png"), "attribution": ATTRIBUTION},
        {"name": "Cartographic Boundary Files 2021 (states and coast), as simplified for data/geo/base", "publisher": "U.S. Census Bureau", "url": "https://www.census.gov/geographies/mapping-files/time-series/geo/cartographic-boundary.html",
         "licence": PUBLIC_DOMAIN_US, "vintage": CENSUS.vintage, "retrieved": day("geo_census", "cb_2021_us_county_500k.zip")},
        {"name": "1:10 million lakes, Canada, Mexico and other land, as prepared for data/geo/base", "publisher": "Natural Earth", "url": "https://www.naturalearthdata.com/",
         "licence": "Public domain (Natural Earth terms of use)", "vintage": "; ".join(sorted({of_natural_earth(f) for f in earth})), "retrieved": day("geo_natural_earth", "ne_10m_lakes.zip"),
         "attribution": "Made with Natural Earth"},
    ]
