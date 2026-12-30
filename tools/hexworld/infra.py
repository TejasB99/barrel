"""Offshore platforms and the outlines of oil fields, in ``data/geo/infra``.

    ./.venv/Scripts/python.exe -X utf8 tools/hexworld/infra.py             from the downloads kept in data/raw/hexworld
    ./.venv/Scripts/python.exe -X utf8 tools/hexworld/infra.py --refresh   ask the sources for newer copies first

Platforms come from the Bureau of Ocean Energy Management (BOEM), outlines from the Energy Information Administration
(EIA). Each file says where it came from, under ``sources``.
"""

from __future__ import annotations

import argparse
import calendar
import csv
import io
import json
import re
import struct
import zipfile
from pathlib import Path
from typing import Iterator

import numpy as np
import rasters as R
import shapely
from geo import LOWER_48
from pyproj import Transformer
from shapely.geometry import MultiPolygon, Point, Polygon
from shapely.geometry.base import BaseGeometry
from sources import BASE, FOLDER, Context, context

from geo_common import PUBLIC_DOMAIN_US, RawFile, atomic_write_bytes, check_zip, feature, rounded, utc_now  # noqa: E402
from geo_editions import copied, of_zip  # noqa: E402
from geo_shapefile import read_zip  # noqa: E402

PLATFORMS_FILE, FIELDS_FILE = BASE / "infra" / "offshore_platforms.geojson", BASE / "infra" / "oil_fields.geojson"


def write(path: Path, title: str, features: list[dict], sources: list[dict], fields: dict[str, str], notes: list[str]) -> None:
    data = json.dumps({"type": "FeatureCollection", "title": title, "built": utc_now(), "sources": sources, "fields": fields, "notes": notes, "features": features}, separators=(",", ":"), ensure_ascii=False)
    atomic_write_bytes(path, data.encode("utf-8"))
    print(f"{path.name}: {len(features)} features, {len(data.encode('utf-8')):,} bytes")


def credit(name: str, publisher: str, url: str, vintage: str, files: list[RawFile], attribution: str = "") -> dict:
    """``attribution`` is the credit that the source asks for. Without one, the map names the publisher."""
    return {"name": name, "publisher": publisher, "url": url, "licence": PUBLIC_DOMAIN_US, "vintage": vintage, "retrieved": max(f.retrieved_at[:10] for f in files), "download": [f.url for f in files],
            **({"attribution": attribution} if attribution else {})}


def credits() -> list[dict]:
    """The sources of both files, for the manifest: the map shows its credits from there."""
    return [{**source, "file": f"infra/{path.name}"} for path in (PLATFORMS_FILE, FIELDS_FILE) for source in json.loads(path.read_bytes())["sources"]]


# ---------------------------------------------------------------------------
# Offshore platforms
# ---------------------------------------------------------------------------
BOEM = "https://www.data.boem.gov/Platform/Files/"
DEEP = 1000                     # feet. BOEM lists every structure in deeper water as a permanent deepwater platform.

# Names of the Gulf's lease areas, from the list on https://www.data.boem.gov/Leasing/LeaseAreaBlock/Default.aspx
AREAS = {
    "AC": "Alaminos Canyon", "BA": "Brazos", "BM": "Bay Marchand", "BS": "Breton Sound", "EB": "East Breaks", "EC": "East Cameron", "EI": "Eugene Island", "EW": "Ewing Bank",
    "GA": "Galveston", "GB": "Garden Banks", "GC": "Green Canyon", "GI": "Grand Isle", "HI": "High Island", "KC": "Keathley Canyon", "MC": "Mississippi Canyon", "MI": "Matagorda Island",
    "MO": "Mobile", "MP": "Main Pass", "MU": "Mustang Island", "PL": "South Pelto", "SM": "South Marsh Island", "SP": "South Pass", "SS": "Ship Shoal", "ST": "South Timbalier",
    "VK": "Viosca Knoll", "VR": "Vermilion", "WC": "West Cameron", "WD": "West Delta", "WR": "Walker Ridge",
}
# BOEM's codes, from https://www.data.boem.gov/Main/HtmlPage.aspx?page=platformStructuresFields
TYPES = {
    "CAIS": "Caisson", "CT": "Compliant tower", "FIXED": "Fixed platform", "FPSO": "Floating production, storage and offloading", "MOPU": "Mobile production unit",
    "MTLP": "Mini tension leg platform", "SEMI": "Semi-submersible", "SPAR": "Spar", "TLP": "Tension leg platform",
}
FLOATING = {"FPSO", "MTLP", "SEMI", "SPAR", "TLP"}
# BOEM keeps 15 characters of a name, so the last word of these is cut.
CUT = {"Seahorse Pro": "Seahorse", "Matterhorn Se": "Matterhorn", "Allegheny Sea": "Allegheny"}


def table(file: RawFile, name: str, columns: tuple[str, ...] | None = None) -> Iterator[dict[str, str]]:
    """Rows of a comma-separated table inside a zip file. The Pacific tables have no header, so they need ``columns``."""
    with zipfile.ZipFile(file.path) as z, z.open(next(n for n in z.namelist() if n.endswith(name))) as raw:
        for row in csv.DictReader(io.TextIOWrapper(raw, encoding="latin-1", newline=""), columns):
            yield {k: (v or "").strip() for k, v in row.items() if k}


def gulf(ctx: Context) -> tuple[list[dict], list[RawFile]]:
    """Structures that still stand and are major, or stand in deep water.

    BOEM's own mark for "major" is missing on fifteen of the newest deepwater platforms, Jack/St. Malo and Delta House
    among them. The depth rule brings them back.
    """
    file = ctx.fetch(FOLDER, "boem_gulf_structures.zip", BOEM + "PlatStrucRawData.zip", check_zip)
    datum = Transformer.from_crs(4267, 4326, always_xy=True)          # BOEM gives Gulf positions on the datum of 1927
    rows = []
    for r in table(file, "mv_platstruc_structures.txt"):
        depth = float(r["WATER_DEPTH"])
        if r["REMOVAL_DATE"] or (r["MAJ_STRUC_FLAG"] != "Y" and depth < DEEP):
            continue
        letter, _, given = r["STRUCTURE_NAME"].partition("(")
        given = given.rstrip(") ")
        given = CUT.get(given, given.title() if given.isupper() else given)
        kind, block, letter = r["STRUC_TYPE_CODE"], " ".join(r["BLOCK_NUMBER"].split()), letter.strip()
        lon, lat = datum.transform(float(r["LONGITUDE"]), float(r["LATITUDE"]))
        rows.append({
            "id": f"gulf-{r['COMPLEX_ID_NUM']}-{r['STRUCTURE_NUMBER']}", "name": given or f"{AREAS[r['AREA_CODE']]} {block} {letter}".strip(), "named": bool(given) or None, "waters": "Gulf",
            "area": r["AREA_CODE"], "area_name": AREAS[r["AREA_CODE"]], "block": block, "structure": letter, "type": TYPES[kind],
            "floating": kind in FLOATING or (kind == "MOPU" and depth >= DEEP) or None, "water_depth_ft": round(depth), "installed": int(r["INSTALL_DATE"][-4:]), "operator": r["BUS_ASC_NAME"], "at": (lon, lat),
        })
    return rows, [file]


def pacific(ctx: Context) -> tuple[list[dict], list[RawFile]]:
    """The platforms off California. Three tables hold what one table holds for the Gulf; none names the operator."""
    files = [ctx.fetch(FOLDER, f"boem_pacific_{n}.zip", f"{BOEM}plat{n}pacdelimit.zip", check_zip) for n in ("stru", "mast", "loc")]
    depth = {r["complex"]: r["depth"] for r in table(files[1], "platmastpacdelimit.txt", ("complex", *(f"_{i}" for i in range(19)), "depth"))}
    spot = {(r["complex"], r["number"]): (float(r["lon"]), float(r["lat"])) for r in table(files[2], "platlocpacdelimit.txt", ("_0", "complex", "number", *(f"_{i}" for i in range(3, 12)), "lon", "lat"))}
    columns = ("area", "block", "_2", "complex", "_4", "_5", "installed", "_7", "major", "_9", "removed", "_11", "_12", "_13", "name", "number")
    rows = []
    for r in table(files[0], "platstrupacdelimit.txt", columns):
        if r["removed"] or r["major"] != "Y":
            continue
        name = r["name"].title()
        rows.append({
            "id": f"pacific-{r['complex']}-{r['number']}", "name": f"Platform {name}" if len(name) == 1 else name, "named": True, "waters": "Pacific", "area": r["area"], "block": r["block"],
            "type": TYPES["FIXED"], "water_depth_ft": round(float(depth[r["complex"]])), "installed": int(r["installed"][:4]), "at": spot[r["complex"], r["number"]],
        })
    return rows, files


def platforms(ctx: Context) -> list[dict]:
    (south, south_files), (west, west_files) = gulf(ctx), pacific(ctx)
    # Named platforms first, deepest first: a reader that takes only the first few gets the important ones.
    rows = sorted(south + west, key=lambda r: (not r["named"], -r["water_depth_ft"], r["id"]))
    features = [feature(rounded(Point(r.pop("at"))), r) for r in rows]
    write(PLATFORMS_FILE, "Offshore oil and gas platforms in federal waters", features, [
        credit("Platform structures, Gulf of America (raw data)", "Bureau of Ocean Energy Management", "https://www.data.boem.gov/Main/RawData.aspx", of_zip(south_files[0]), south_files),
        credit("Platform structures, masters and locations, Pacific", "Bureau of Ocean Energy Management", "https://www.data.boem.gov/Main/Platform.aspx", of_zip(west_files[0]), west_files),
    ], {
        "id": "BOEM's complex number and structure number.", "name": "Name in BOEM's table. Without one: area, block and structure letter.", "named": "True when BOEM's table gives a name. Left out otherwise.",
        "waters": "Gulf or Pacific.", "area": "BOEM's code of the lease area. SM means South Marsh Island in the Gulf, and another area in the Pacific.", "area_name": "Name of the lease area. Gulf only.",
        "block": "Lease block.", "structure": "Letter of the structure in its block. Gulf only.", "type": "Kind of structure in BOEM's words.", "floating": "True for a floating platform. Left out for one that stands on the sea floor.",
        "water_depth_ft": "Depth of the water in feet.", "installed": "Year of installation.", "operator": "Company in BOEM's table. Gulf only.",
    }, [
        "Structures without a removal date that BOEM marks as major (at least 6 completions, or more than 2 pieces of production equipment), and every structure in 1,000 feet of water or more.",
        "The table does not say what a platform produces, or whether it produces today. Platforms in state waters are not in it.",
    ])
    return rows


# ---------------------------------------------------------------------------
# Oil fields
# ---------------------------------------------------------------------------
EIA = "https://www.eia.gov/maps/map_data/"
DETAIL = 1.5                    # km. The smallest hexagon is 14 km wide.
SPECK = 40                      # km2. Smaller separate pieces of an outline are left out.

# The plays whose output EIA reports each month, by EIA's own number for the outline: name here, producing area as in
# /api/map/basins, code of the formation in EIA's Short-Term Energy Outlook. TOPR + code is its tight oil and SNGPR +
# code its shale gas. EIA names Monterey as a tight oil play, but reports it only within a total.
PLAYS = {
    "BAK001": ("Bakken", "BAKKEN", "BK"), "THR001": ("Three Forks", "BAKKEN", "BK"), "EAG001": ("Eagle Ford", "EAGLE_FORD", "EF"),
    "WOL001": ("Wolfcamp (Delaware)", "PERMIAN", "PM"), "WOL002": ("Wolfcamp (Midland)", "PERMIAN", "PM"), "SPR001": ("Spraberry", "PERMIAN", "PM"), "BON001": ("Bone Spring", "PERMIAN", "PM"),
    "DEL001": ("Delaware", "PERMIAN", "PM"), "GLO001": ("Glorieta-Yeso", "PERMIAN", "PM"), "ABO001": ("Abo-Yeso", "PERMIAN", "PM"),
    "NIO001": ("Niobrara (Denver)", "OTHER_LOWER_48", "NI"), "NIO003": ("Niobrara (North Park)", "OTHER_LOWER_48", "NI"), "NIO004": ("Niobrara (Piceance)", "OTHER_LOWER_48", "NI"),
    "NIO005": ("Niobrara (Powder River)", "OTHER_LOWER_48", "NI"), "NIO006": ("Niobrara-Mowry (Powder River)", "OTHER_LOWER_48", "NI"), "HIL001": ("Hilliard-Baxter-Mancos-Niobrara", "OTHER_LOWER_48", "NI"),
    "WOO001": ("Woodford (Anadarko)", "OTHER_LOWER_48", "WF"), "WOO002": ("Woodford (Ardmore)", "OTHER_LOWER_48", "WF"), "WOO003": ("Woodford-Caney (Arkoma)", "OTHER_LOWER_48", "WF"),
    "HAY001": ("Haynesville-Bossier", "HAYNESVILLE", "HA"), "MARP01": ("Marcellus", "APPALACHIA", "MC"), "UTI001": ("Utica", "APPALACHIA", "UA"),
    "BAR001": ("Barnett", "OTHER_LOWER_48", "BN"), "FAY001": ("Fayetteville", "OTHER_LOWER_48", "FY"),
    "MON001": ("Monterey (Los Angeles)", "OTHER_LOWER_48", ""), "MON002": ("Monterey (Ventura)", "OTHER_LOWER_48", ""), "MON003": ("Monterey (Santa Maria)", "OTHER_LOWER_48", ""),
    "MON004": ("Monterey (offshore Santa Maria and Ventura)", "OTHER_LOWER_48", ""), "MON005": ("Monterey-Temblor (San Joaquin)", "OTHER_LOWER_48", ""),
}
OIL_SERIES = {"BK", "EF", "PM", "NI", "WF"}
BASIN_NAMES = {"Pardox": "Paradox", "Snt Maria-Ventura OS": "Santa Maria and Ventura, offshore", "TX-LA-MS Salt": "Texas-Louisiana-Mississippi Salt", "Ft. Worth": "Fort Worth", "Park": "North Park", "Valley And Ridge": "Valley and Ridge"}
NOT_BASINS = {"Cherokee Platform", "Montana Thrust Belt", "Valley and Ridge"}
BASIN_AREAS = {"Permian": "PERMIAN", "Williston": "BAKKEN", "Appalachian": "APPALACHIA"}


def edition(file: RawFile) -> str:
    """The month in the name of the shape file. EIA writes it in letters for these two, as in ``ShalePlays_US_EIA_Dec2021.shp``."""
    with zipfile.ZipFile(file.path) as z:
        found = re.search(r"_([A-Z][a-z]{2})(\d{4})", next(n for n in z.namelist() if n.endswith(".shp")))
    months = dict(zip(calendar.month_abbr, calendar.month_name))
    return f"{months[found[1]]} {found[2]}" if found and found[1] in months else copied(file)


def basin_name(text: str) -> str:
    text = text.title().replace("Tx-La-Ms", "TX-LA-MS") if text.isupper() else text
    text = text.removesuffix(" Basin")
    return BASIN_NAMES.get(text, text)


def raw_shape(path: Path, number: int) -> BaseGeometry:
    """Polygon record ``number`` of a shapefile, from its outer rings alone.

    The shared reader returns nothing for an outline that crosses itself in a certain way. EIA's Three Forks does.
    """
    with zipfile.ZipFile(path) as z:
        data = z.read(next(n for n in z.namelist() if n.lower().endswith(".shp")))
    at = 100
    for _ in range(number):
        at += 8 + 2 * struct.unpack_from(">i", data, at + 4)[0]
    parts, points = struct.unpack_from("<2i", data, at + 8 + 36)
    starts = [*struct.unpack_from(f"<{parts}i", data, at + 8 + 44), points]
    xy = np.frombuffer(data, "<f8", 2 * points, at + 8 + 44 + 4 * parts).reshape(-1, 2)
    return shapely.union_all([shapely.make_valid(Polygon(xy[a:b])) for a, b in zip(starts, starts[1:]) if b - a > 3])


def polygons(shape: BaseGeometry) -> MultiPolygon:
    """Only the areas of a shape: repairs can leave loose lines and points behind."""
    parts = [shape]
    while any(hasattr(p, "geoms") for p in parts):
        parts = [q for p in parts for q in getattr(p, "geoms", [p])]
    return MultiPolygon([p for p in parts if p.geom_type == "Polygon" and not p.is_empty])


def flat(shape: BaseGeometry) -> BaseGeometry:
    out = shapely.transform(shape, lambda c: np.column_stack(LOWER_48(c[:, 0], c[:, 1])))
    return polygons(shapely.make_valid(out))


def oil_fields(ctx: Context) -> list[dict]:
    plays = ctx.fetch(FOLDER, "eia_shale_plays.zip", EIA + "TightOil_ShaleGas_Plays_Lower48_EIA.zip", check_zip)
    basins = ctx.fetch(FOLDER, "eia_sedimentary_basins.zip", EIA + "SedimentaryBasins_US_EIA.zip", check_zip)
    states = [(p["postal"], flat(s).simplify(0.5)) for p, s in R.shapes("base/us_states.geojson") if p["postal"] not in ("AK", "HI")]
    rows = []
    for number, (p, shape) in enumerate(read_zip(plays.path)):
        if p["ID"] in PLAYS:
            name, area, code = PLAYS[p["ID"]]
            rows.append(({"id": p["ID"].lower(), "name": name, "kind": "play", "basin": basin_name(p["Basin"]), "output_area": area,
                          "oil_series": f"STEO.TOPR{code}.M" if code in OIL_SERIES else None, "gas_series": f"STEO.SNGPR{code}.M" if code else None, "area_km2": round(p["Area_sq_km"])}, raw_shape(plays.path, number) if shape.is_empty else shape))
    missing = PLAYS.keys() - {r["id"].upper() for r, _ in rows}
    if missing:
        raise ValueError(f"EIA's file no longer holds these plays: {', '.join(sorted(missing))}")
    for p, shape in read_zip(basins.path):
        name = basin_name(p["NAME"])
        rows.append(({"id": "basin-" + name.lower().replace(" ", "-"), "name": name if name in NOT_BASINS else f"{name} Basin", "kind": "basin", "output_area": BASIN_AREAS.get(name, "OTHER_LOWER_48"), "area_km2": round(p["Area_sq_km"])}, shape))
    features = []
    for row, shape in sorted(rows, key=lambda r: (r[0]["kind"] == "basin", r[0]["name"])):
        shape = flat(shape)
        if abs(shape.area - row["area_km2"]) > 0.03 * row["area_km2"]:
            raise ValueError(f"{row['name']}: {shape.area:,.0f} km2 on the map, {row['area_km2']:,} km2 in EIA's table")
        share = {code: shape.intersection(s).area / shape.area for code, s in states if shape.intersects(s)}
        row["states"] = sorted((c for c, v in share.items() if v >= 0.01), key=lambda c: -share[c]) or [min(states, key=lambda s: s[1].distance(shape))[0]]
        small = polygons(shapely.make_valid(shape.simplify(DETAIL)))
        parts = [p for p in small.geoms if p.area >= SPECK] or [max(small.geoms, key=lambda p: p.area)]
        middle = shapely.maximum_inscribed_circle(max(parts, key=lambda p: p.area), tolerance=2)
        row["label"] = [round(float(v), 3) for v in LOWER_48(*shapely.get_coordinates(middle)[0], inverse=True)]
        parts = [Polygon(p.exterior, [h for h in p.interiors if Polygon(h).area >= SPECK]) for p in parts]
        shape = shapely.transform(MultiPolygon(parts) if len(parts) > 1 else parts[0], lambda c: np.column_stack(LOWER_48(c[:, 0], c[:, 1], inverse=True)))
        features.append(feature(rounded(shape, 3), row))
    write(FIELDS_FILE, "Producing shale plays and sedimentary basins of the lower 48 states", features, [
        credit("Tight oil and shale gas plays, lower 48 states", "U.S. Energy Information Administration", "https://www.eia.gov/maps/maps.htm", edition(plays), [plays],
               "U.S. Energy Information Administration, Enverus DrillingInfo Inc., the U.S. Geological Survey"),
        credit("Sedimentary basins, lower 48 states", "U.S. Energy Information Administration", "https://www.eia.gov/maps/maps.htm", edition(basins), [basins]),
    ], {
        "id": "EIA's number for a play. For a basin, its name.", "name": "Name of the play or basin.", "kind": "play or basin.", "basin": "Basin that holds the play.",
        "states": "States that hold at least 1% of the outline, largest share first. For an outline at sea, the nearest state.", "output_area": "Producing area with crude output in /api/map/basins. Matched by name for this map.",
        "oil_series": "Monthly tight oil output of the whole formation in EIA's Short-Term Energy Outlook. Several outlines share one series: never add them up.", "gas_series": "The same for shale gas.",
        "area_km2": "Area in EIA's table.", "label": "Longitude and latitude of a good place for the name.",
    }, [
        "Plays: only those whose output EIA reports each month, and the Monterey plays, which EIA lists as tight oil. Basins: all that EIA draws. Not every basin yields oil today.",
        "EIA draws no outline for Alaska, Nevada or Florida, and none for the Austin Chalk or Mississippian plays.",
        f"Outlines are simplified to about {DETAIL} km.",
    ])
    return [r for r, _ in rows]


def build(ctx: Context) -> None:
    platforms(ctx)
    oil_fields(ctx)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--refresh", action="store_true")
    build(context(parser.parse_args().refresh))


if __name__ == "__main__":
    main()
