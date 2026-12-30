"""City labels, ranked so that they thin out sensibly as the map zooms out.

Petroleum market cities come first, then other cities by importance. Each city appears
at the first zoom level where its label is clear of every more important city.
"""

from __future__ import annotations

import csv
import io
import unicodedata
import zipfile
from collections import defaultdict

import numpy as np
import shapely
from geo_common import PUBLIC_DOMAIN_US, Context, Credit, Layer, RawFile, check_csv, check_zip, distance_km, feature, to_mercator_degrees
from geo_editions import of_natural_earth, of_zip
from geo_shapefile import read_zip
from geo_world import NATURAL_EARTH_LICENCE

POPULATION_URL = "https://www2.census.gov/programs-surveys/popest/datasets/2020-2025/cities/totals/sub-est2025.csv"
GAZETTEER_URL = "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2025_Gazetteer/2025_Gaz_place_national.zip"
NAMES_URL = "https://prd-tnm.s3.amazonaws.com/StagedProducts/GeographicNames/Topical/PopulatedPlaces_National_Text.zip"
PLACES_URL = "https://naciscdn.org/naturalearth/10m/cultural/ne_10m_populated_places.zip"

# In label order. Cushing is small but sets the price of US crude, so it goes ahead of its larger neighbours.
MARKET_CITIES = [
    ("Houston", "TX"), ("New York", "NY"), ("Chicago", "IL"), ("Los Angeles", "CA"), ("Cushing", "OK"), ("New Orleans", "LA"),
    ("San Francisco", "CA"), ("Seattle", "WA"), ("Boston", "MA"), ("Minneapolis", "MN"), ("Philadelphia", "PA"),
    ("Corpus Christi", "TX"), ("Portland", "OR"), ("Tulsa", "OK"), ("Oklahoma City", "OK"), ("Baton Rouge", "LA"),
    ("Lake Charles", "LA"), ("Port Arthur", "TX"), ("Beaumont", "TX"), ("Linden", "NJ"), ("Pasadena", "TX"),
]
CENSUS_NAMES = {                              # legal names that nobody uses on a map
    "Nashville-Davidson": "Nashville", "Louisville/Jefferson County": "Louisville", "Lexington-Fayette": "Lexington",
    "Urban Honolulu": "Honolulu", "Boise City": "Boise", "Augusta-Richmond County": "Augusta", "Macon-Bibb County": "Macon",
    "Athens-Clarke County": "Athens", "San Buenaventura (Ventura)": "Ventura",
}
STATE_NAMES = {"Distrito Federal": "Ciudad de México"}      # renamed in 2016
MISPLACED = ("Mazatlán", "Sonora")     # Natural Earth lists Mazatlán twice. The city is in Sinaloa; the other point is 700 km away.
ENDINGS = (" (balance)", " metropolitan government", " metro government", " consolidated government", " unified government",
           " urban county", " city and borough", " municipality", " borough", " village", " city", " town", " CDP")
SMALLEST = 30_000                             # people; market cities are kept whatever their size
FIRST_ZOOM, LAST_ZOOM = 2.0, 8.5
MARKET_ZOOM, MINOR_ZOOM = 3.0, 6.5            # latest start for a market city with room, and start for a place Natural Earth omits
LABEL_HEIGHT = 19                             # pixels, with a little air above and below


def inputs(ctx: Context) -> list[RawFile]:
    return [
        ctx.fetch("geo_census", "sub-est2025.csv", POPULATION_URL, check_csv("SUMLEV", "PLACE", "POPESTIMATE2025")),
        ctx.fetch("geo_census", "2025_Gaz_place_national.zip", GAZETTEER_URL, check_zip),
        ctx.fetch("geo_natural_earth", "ne_10m_populated_places.zip", PLACES_URL, check_zip),
        ctx.fetch("geo_usgs", "PopulatedPlaces_National_Text.zip", NAMES_URL, check_zip),
    ]


def names_credit(file: RawFile) -> Credit:
    return Credit("US Geological Survey, Geographic Names Information System, populated places", NAMES_URL, PUBLIC_DOMAIN_US, of_zip(file), "US Geological Survey")


def credits(files: list[RawFile]) -> list[Credit]:
    """The two Census files carry their year in their address, so theirs is fixed here with it."""
    earth = of_natural_earth(files[2])
    return [
        Credit("US Census Bureau, City and Town Population Totals 2020 to 2025", POPULATION_URL, PUBLIC_DOMAIN_US, "Population on 1 July 2025", "US Census Bureau"),
        names_credit(files[3]),
        Credit("US Census Bureau, 2025 Gazetteer Files, places", GAZETTEER_URL, PUBLIC_DOMAIN_US, "2025 edition", "US Census Bureau"),
        Credit(f"{earth}, populated places at 1:10 million", PLACES_URL, NATURAL_EARTH_LICENCE, earth, "Made with Natural Earth"),
    ]


def _plain_name(name: str) -> str:
    for ending in ENDINGS:
        name = name.removesuffix(ending)
    return CENSUS_NAMES.get(name, name)


def _table(path, wanted: str = ".txt") -> list[dict]:
    """The first text table in a zip file. The Census Bureau and the USGS both separate columns with a bar."""
    with zipfile.ZipFile(path) as z:
        name = next(n for n in z.namelist() if n.lower().endswith(wanted))
        return list(csv.DictReader(io.StringIO(z.read(name).decode("utf-8-sig")), delimiter="|"))


def _match_key(name: str, state: str) -> tuple[str, str]:
    """Agencies spell some names differently: accents, the Hawaiian okina, and Saint or St."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c) and c not in "\u02bb\u2018\u2019'")
    return plain.lower().replace("saint ", "st. ").replace("ft.", "fort").replace(",  d.c.", "").replace("  ", " "), state


def town_centres(file: RawFile) -> dict[tuple[str, str], list[tuple[float, float]]]:
    """USGS coordinates of each named town. Two towns in one state can share a name, so each key holds a list."""
    out = defaultdict(list)
    for r in _table(file.path):
        out[_match_key(r["feature_name"], r["state_name"])].append((float(r["prim_long_dec"]), float(r["prim_lat_dec"])))
    return out


def _nearest(options: list[tuple[float, float]], lon: float, lat: float, limit_km: float) -> tuple[float, float] | None:
    ranked = sorted((float(distance_km(lon, lat, x, y)), x, y) for x, y in options)
    return ranked[0][1:] if ranked and ranked[0][0] <= limit_km else None


def us_cities(files: list[RawFile]) -> list[dict]:
    """Every US city over the size limit, with its latest population and position."""
    points = {r["GEOID"]: r for r in _table(files[1].path)}
    centres = town_centres(files[3])
    natural_earth = {}
    for a, _ in read_zip(files[2].path, lambda r: r["ADM0_A3"] == "USA"):
        natural_earth.setdefault(_match_key(a["NAME"], a["ADM1NAME"]), a)
    out = []
    for r in csv.DictReader(io.StringIO(files[0].path.read_bytes().decode("latin-1"))):
        point = points.get(r["STATE"] + r["PLACE"])
        if r["SUMLEV"] != "162" or point is None:
            continue
        name, people = _plain_name(r["NAME"]), int(r["POPESTIMATE2025"])
        market = MARKET_CITIES.index((name, point["USPS"])) if (name, point["USPS"]) in MARKET_CITIES else None
        if people < SMALLEST and market is None:
            continue
        key, lon, lat = _match_key(name, r["STNAME"]), float(point["INTPTLONG"]), float(point["INTPTLAT"])
        known = natural_earth.get(key)
        importance, metro, floor = (known["SCALERANK"], known["POP_MAX"], known["MIN_ZOOM"] - 1) if known else (9, people, MINOR_ZOOM)
        # The Census point is the middle of the legal area, which can lie far offshore. The USGS point is the centre of town.
        centre = _nearest(centres.get(key, []), lon, lat, 80)
        if centre is None and market is not None:
            raise ValueError(f"No USGS town centre for {name}, {point['USPS']}")
        lon, lat = centre or (lon, lat)
        out.append({"name": name, "state": point["USPS"], "country": "USA", "population": people, "basis": "city",
                    "lon": lon, "lat": lat, "order": (0, market) if market is not None else (1, importance, -metro),
                    "market": market is not None, "floor": min(floor - 1, MARKET_ZOOM) if market is not None else floor})
    missing = [c for c in MARKET_CITIES if c not in {(o["name"], o["state"]) for o in out}]
    if missing:
        raise ValueError(f"Market cities not found in the Census file: {missing}")
    return out


def neighbour_cities(files: list[RawFile]) -> list[dict]:
    """Main cities of Canada and Mexico, for orientation. They start one zoom level later than their US equivalents."""
    out = []
    rows = [a for a, _ in read_zip(files[2].path, lambda r: r["ADM0_A3"] in {"CAN", "MEX"} and r["POP_MAX"] >= 60_000 and (r["NAME"], r["ADM1NAME"]) != MISPLACED)]
    for a in sorted(rows, key=lambda a: -a["POP_MAX"]):
        name, state = a["NAME"], STATE_NAMES.get(a["ADM1NAME"], a["ADM1NAME"])
        out.append({"name": name, "state": state, "country": a["ADM0_A3"], "population": a["POP_MAX"], "basis": "metro_estimate",
                    "lon": a["LONGITUDE"], "lat": a["LATITUDE"], "order": (1, a["SCALERANK"], -a["POP_MAX"]), "market": False, "floor": a["MIN_ZOOM"]})
    return out


def first_zoom(cities: list[dict]) -> np.ndarray:
    """The first zoom level at which each label is clear of every more important one. NaN if that is past LAST_ZOOM.

    ``cities`` must be in order of importance. Two labels are clear when their boxes do not
    touch and their points are a comfortable distance apart. Both get easier as the map zooms in.
    """
    xy = to_mercator_degrees(np.array([[c["lon"], c["lat"]] for c in cities]))
    half_width = np.array([len(c["name"]) * 3.1 + 8 for c in cities])     # pixels, for an 11 px condensed font
    apart = np.array([46.0 if c["market"] else 90.0 for c in cities])      # clear space that keeps the map calm
    zoom = np.full(len(cities), np.nan)
    for i, city in enumerate(cities):
        kept = np.flatnonzero(~np.isnan(zoom[:i]))
        dx, dy = np.maximum(np.abs(xy[kept] - xy[i]), 1e-9).T              # degrees
        boxes = np.minimum((half_width[kept] + half_width[i]) / dx, LABEL_HEIGHT / dy)
        points = np.minimum(apart[kept], apart[i]) / np.hypot(dx, dy)
        pixels_per_degree = np.maximum(boxes, points).max(initial=1.0)
        level = max(FIRST_ZOOM, city["floor"], np.log2(pixels_per_degree * 360 / 512))
        if level <= LAST_ZOOM:
            zoom[i] = np.ceil(level * 10) / 10
    return zoom


def build(ctx: Context) -> list[Layer]:
    files = inputs(ctx)
    cities = sorted(us_cities(files) + neighbour_cities(files), key=lambda c: (c["order"], c["name"]))
    zoom = first_zoom(cities)
    features = []
    for city, level in zip(cities, zoom):
        if np.isnan(level) and not city["market"]:
            continue
        features.append(feature(shapely.Point(round(city["lon"], 4), round(city["lat"], 4)), {
            "name": city["name"], "state": city["state"], "country": city["country"], "population": city["population"],
            "population_basis": city["basis"], "market": city["market"], "rank": len(features) + 1,
            "min_zoom": float(level) if not np.isnan(level) else LAST_ZOOM,
        }, len(features) + 1))
    return [Layer(
        "cities", "Cities", "base/cities.geojson", features, credits(files),
        "Petroleum market cities come first (market = true), then other cities by importance. min_zoom is the first zoom level at "
        "which an 11-pixel label is clear of every city with a better rank. Use rank as the symbol sort key. A city label is for "
        "orientation: it is not a pricing point. In the United States the position is the town centre recorded by the USGS. In "
        "Canada and Mexico it can be up to 10 km off.",
        {"name": "City name", "state": "Postal code in the United States, province or state name elsewhere", "country": "USA, CAN or MEX",
         "population": "People. United States: the city itself on 1 July 2025. Canada and Mexico: see population_basis",
         "population_basis": "city (Census estimate) or metro_estimate (Natural Earth, undated, for the wider urban area)",
         "market": "true for petroleum market cities", "rank": "1 is the most important", "min_zoom": "First MapLibre zoom level for the label"},
        files, {"cities": len(features), "market_cities": sum(c["market"] for c in cities)}, 300_000)]
